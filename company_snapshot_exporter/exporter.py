"""Orchestrates all fetches and writes the Avro file."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fastavro

from .api_client import HumAPIClient
from .fetchers import (
    fetch_credit_box_results,
    fetch_da_files,
    fetch_files_and_lineage,
    fetch_labeled_accounts,
    fetch_memo,
    fetch_metric_definitions,
    fetch_metrics_with_lineage,
    fetch_statement,
)
from .schema import SCHEMA


def _flatten_urgency(val) -> str | None:
    """Flatten urgency to a string.  Accepts a plain string or a dict with level/evidence."""
    if val is None:
        return None
    if isinstance(val, str):
        return val
    if isinstance(val, dict):
        level = val.get("level", "")
        evidence = val.get("evidence", "")
        return f"{level} — {evidence}" if evidence else level
    return str(val)


def _ensure_string_list(val) -> list[str]:
    """Return a list of strings.  If *val* is a bare string, wrap it."""
    if val is None:
        return []
    if isinstance(val, str):
        return [val]
    return [str(t) for t in val]


def _flatten_next_steps(items: list) -> list[str]:
    """Convert next-step items (may be dicts or strings) into plain strings."""
    out: list[str] = []
    for item in items:
        if isinstance(item, dict):
            parts = [item.get("action", "")]
            if item.get("owner"):
                parts.append(f"Owner: {item['owner']}")
            if item.get("timing"):
                parts.append(f"Timing: {item['timing']}")
            out.append(" | ".join(parts))
        else:
            out.append(str(item))
    return out


def load_deal_intelligence(path: Path) -> dict | None:
    """Load a deal intelligence JSON file and reshape it for the Avro schema."""
    raw = json.loads(path.read_text(encoding="utf-8"))

    # data_sources: dict of name -> {searched, summary, ...} → array of records
    sources = []
    for name, info in (raw.get("data_sources") or {}).items():
        sources.append({
            "source_name": name,
            "used": bool(info.get("searched", info.get("used", False))),
            "findings": str(info.get("summary", info.get("findings", ""))),
        })

    # deal_background
    bg = raw.get("deal_background") or {}
    contacts = []
    for c in bg.get("key_contacts") or []:
        contacts.append({
            "name": str(c.get("name", "")),
            "title": c.get("title"),
            "email": c.get("email"),
        })
    deal_background = {
        "what_they_are_looking_for": bg.get("what_they_are_looking_for"),
        "how_they_came_to_us": bg.get("how_they_came_to_us"),
        "urgency": _flatten_urgency(bg.get("urgency")),
        "key_contacts": contacts,
        "timeline": _ensure_string_list(bg.get("timeline")),
        "open_questions": [str(q) for q in bg.get("open_questions") or []],
    }

    # strategy_to_win
    stw = raw.get("strategy_to_win")
    strategy = None
    if stw:
        comp_pos = []
        for comp_type, argument in (stw.get("why_hum_wins") or {}).items():
            comp_pos.append({
                "competitor_type": comp_type,
                "argument": str(argument),
            })
        strategy = {
            "status": stw.get("status"),
            "hums_pitch": stw.get("hums_pitch"),
            "competitive_positioning": comp_pos,
            "objections": [str(o) for o in stw.get("objections_to_address") or []],
            "next_steps": _flatten_next_steps(stw.get("next_steps") or []),
            "reengagement_line": stw.get("one_liner_to_reengage"),
        }

    return {
        "data_sources": sources,
        "deal_background": deal_background,
        "strategy_to_win": strategy,
    }


def build_snapshot(client: HumAPIClient, company_id: str,
                   deal_intel_path: Path | None = None,
                   opportunity_id: str | None = None) -> dict:
    """Fetch all data and assemble a single snapshot record."""
    print(f"Building snapshot for company {company_id} …")
    t0 = time.time()

    # Phase 1 – memo first (we need opportunity_id for credit boxes)
    memo = fetch_memo(client, company_id, opportunity_id=opportunity_id)
    opportunity_id = memo.get("opportunity_id", "") if memo else ""

    # Phase 2 – independent fetches in parallel
    with ThreadPoolExecutor(max_workers=5) as pool:
        f_is = pool.submit(fetch_statement, client, company_id,
                           "income_statement")
        f_bs = pool.submit(fetch_statement, client, company_id,
                           "balance_sheet")
        f_ml = pool.submit(fetch_metrics_with_lineage, client, company_id)
        f_md = pool.submit(fetch_metric_definitions, client)
        f_fi = pool.submit(fetch_files_and_lineage, client, company_id)

    income_statement = f_is.result()
    balance_sheet = f_bs.result()
    metrics_lineage = f_ml.result()
    definitions = f_md.result()
    files, lineage_edges = f_fi.result()

    # Phase 3 – remaining parallel fetches
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_la = pool.submit(fetch_labeled_accounts, client, company_id)
        f_cb = pool.submit(fetch_credit_box_results, client, opportunity_id)
        f_da = pool.submit(fetch_da_files, client, company_id)

    labeled_accounts = f_la.result()
    cb_results = f_cb.result()
    da_files = f_da.result()

    # Deal intelligence (from local JSON file, not API)
    deal_intel = None
    if deal_intel_path:
        print(f"  Loading deal intelligence from {deal_intel_path} …")
        deal_intel = load_deal_intelligence(deal_intel_path)

    elapsed = time.time() - t0
    print(f"Data fetch complete in {elapsed:.1f}s")

    return {
        "metadata": {
            "snapshot_timestamp": datetime.now(timezone.utc).isoformat(),
            "company_id": company_id,
            "schema_version": "1.0.0",
        },
        "memo": memo,
        "income_statement": income_statement,
        "balance_sheet": balance_sheet,
        "metrics_with_lineage": metrics_lineage,
        "metric_definitions": definitions,
        "files": files,
        "file_lineage": lineage_edges,
        "labeled_accounts": labeled_accounts,
        "credit_box_results": cb_results,
        "data_association_files": da_files,
        "deal_intelligence": deal_intel,
    }


def write_avro(snapshot: dict, output_dir: Path) -> Path:
    """Serialise the snapshot as a single-record Avro file.

    Filenames include a UTC timestamp so repeated exports for the same
    company accumulate rather than overwriting each other.
    """
    parsed = fastavro.parse_schema(SCHEMA)
    cid = snapshot["metadata"]["company_id"]
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filepath = output_dir / f"company_{cid}_{ts}.avro"
    with open(filepath, "wb") as fh:
        fastavro.writer(fh, parsed, [snapshot])
    return filepath


def print_summary(snapshot: dict) -> None:
    n = lambda key: len(snapshot.get(key, []))  # noqa: E731
    memo = snapshot.get("memo")
    print(f"  Memo fields:        {len(memo['fields']) if memo else 0}")
    is_ = snapshot.get("income_statement")
    bs_ = snapshot.get("balance_sheet")
    print(f"  IS accounts:        {len(is_['accounts']) if is_ else 0}")
    print(f"  BS accounts:        {len(bs_['accounts']) if bs_ else 0}")
    print(f"  Metrics w/lineage:  {n('metrics_with_lineage')}")
    print(f"  Metric definitions: {n('metric_definitions')}")
    print(f"  Files:              {n('files')}")
    print(f"  Lineage edges:      {n('file_lineage')}")
    print(f"  Labeled accounts:   {n('labeled_accounts')}")
    print(f"  Credit box results: {n('credit_box_results')}")
    print(f"  DA files:           {n('data_association_files')}")
    di = snapshot.get("deal_intelligence")
    print(f"  Deal intelligence:  {'yes' if di else 'no'}")
