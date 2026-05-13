"""Data-fetching functions – one per data domain.

Each function talks to one (or a few) backend endpoints, normalises the
response into the shape required by the Avro schema, and returns plain
dicts ready for serialisation.
"""

from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Optional

import requests

from .api_client import HumAPIClient
from .constants import (
    DERIVED_METRIC_LABELS,
    LINEAGE_LABELS,
    MEMO_FIELD_IDS,
)

DEBUG = os.environ.get("DEBUG", "").lower() in ("1", "true", "yes")


def _dbg(msg: str) -> None:
    if DEBUG:
        print(f"    [DEBUG] {msg}", file=sys.stderr)


# ── helpers ───────────────────────────────────────────────────────────

def _s(v: Any) -> str | None:
    """Coerce to str or None."""
    return str(v) if v is not None else None


def _extract_field_value(field: dict) -> str | float | None:
    fv = field.get("field_value") or field.get("fieldValue")
    if fv is None:
        return None
    if isinstance(fv, dict):
        val = fv.get("value")
        if isinstance(val, (int, float)):
            return float(val)
        return str(val) if val is not None else None
    return str(fv)


def _make_lineage(lin: dict) -> dict | None:
    """Build a ValueLineage dict from finance's lineage meta. Only labeled
    fields are populated here — cleaned_file_id, raw_file_id, and raw_loc
    are resolved separately and patched in later via raw_lineage.resolve_cell.
    """
    if not lin:
        return None
    loc = lin.get("loc")
    if isinstance(loc, dict):
        loc_str = f"r{loc.get('row', '')}v{loc.get('val', loc.get('col', ''))}"
    elif isinstance(loc, str):
        loc_str = loc
    else:
        loc_str = None
    return {
        "account_id": str(lin.get("account_id", lin.get("accountId", ""))),
        "data_asset_id": str(lin.get("data_asset_id", lin.get("dataAssetId", ""))),
        "cleaned_file_id": None,
        "raw_file_id": None,
        "orig_period": str(lin.get("orig_period", lin.get("origPeriod", ""))),
        "labeled_loc": loc_str,
        "raw_loc": None,
    }


def _extract_number(val: Any) -> float | None:
    """Extract a numeric value from the Rust-serialized {Number: N} or {number: N} or plain N."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, dict):
        return _extract_number(
            val.get("Number", val.get("number")))
    return None


def _parse_expr(expr: dict, comps: list[dict[str, Any]]) -> str:
    """Recursively parse a lineage expression tree into a formula string.

    Handles both PascalCase (from Rust: Add, Sub, Mul, Div, Value, Abs)
    and lowercase (from camelCased responses: add, sub, mul, div, value, abs).
    Leaf values are appended to *comps* and referenced as $0, $1, ... in
    the returned formula string.
    """
    # Leaf: {"Value": {"value": {"Number": N}, "meta": {...}}}
    for vkey in ("Value", "value"):
        if vkey in expr:
            leaf = expr[vkey]
            idx = len(comps)
            comp: dict[str, Any] = {
                "ref": f"${idx}",
                "value": _extract_number(leaf.get("value")),
            }
            meta = leaf.get("meta") or {}
            if meta:
                comp["account_id"] = str(
                    meta.get("account_id", meta.get("accountId", "")))
                comp["data_asset_id"] = str(
                    meta.get("data_asset_id", meta.get("dataAssetId", "")))
                comp["cleaned_file_id"] = None
                comp["raw_file_id"] = None
                comp["orig_period"] = str(
                    meta.get("orig_period", meta.get("origPeriod", "")))
                loc = meta.get("loc")
                if loc:
                    if isinstance(loc, dict):
                        comp["labeled_loc"] = (
                            f"r{loc.get('row', '')}"
                            f"v{loc.get('val', loc.get('col', ''))}")
                    else:
                        comp["labeled_loc"] = str(loc)
                else:
                    comp["labeled_loc"] = None
                comp["raw_loc"] = None
            comps.append(comp)
            return f"${idx}"

    # Abs: {"Abs": <expr>} or {"abs": <expr>}
    for akey in ("Abs", "abs"):
        if akey in expr:
            inner = expr[akey]
            if isinstance(inner, dict):
                return f"|{_parse_expr(inner, comps)}|"

    # Binary ops: {"Add": [<expr>, ...]}
    op_map = {
        "Add": "+", "add": "+",
        "Sub": "-", "sub": "-",
        "Mul": "*", "mul": "*",
        "Div": "/", "div": "/",
    }
    for op_key, symbol in op_map.items():
        if op_key in expr:
            children = expr[op_key]
            if not isinstance(children, list):
                continue
            parts = []
            for child in children:
                if isinstance(child, dict):
                    child_str = _parse_expr(child, comps)
                    # Add parens for lower-precedence sub-expressions
                    needs_parens = (
                        (symbol in ("*", "/") and
                         any(k in child for k in ("Add", "add", "Sub", "sub")))
                        or (symbol == "-" and len(parts) > 0 and
                            any(k in child for k in ("Add", "add", "Sub", "sub")))
                    )
                    parts.append(f"({child_str})" if needs_parens else child_str)
            return f" {symbol} ".join(parts)

    return "?"


def _first_leaf(expr: dict) -> dict | None:
    """Extract the first Value leaf from an expression tree."""
    for vkey in ("Value", "value"):
        if vkey in expr:
            return expr[vkey]
    for key in ("Add", "add", "Sub", "sub", "Mul", "mul",
                "Div", "div", "Abs", "abs"):
        if key in expr:
            child = expr[key]
            if isinstance(child, list) and child:
                return _first_leaf(child[0])
            elif isinstance(child, dict):
                return _first_leaf(child)
    return None


def _preview(data: Any, max_len: int = 300) -> str:
    """Truncated JSON preview for debug output."""
    s = json.dumps(data, default=str)
    return s[:max_len] + ("…" if len(s) > max_len else "")


# ── Investment Memo ───────────────────────────────────────────────────

def fetch_memo(client: HumAPIClient, company_id: str,
               opportunity_id: str | None = None) -> dict | None:
    """Fetch the company's investment memo and all field values.

    If *opportunity_id* is given, select the memo whose opportunity_id
    matches. If no match is found, the call errors out (rather than
    silently picking the wrong opportunity). When omitted, the first
    memo in the response is used.
    """
    print("  Fetching investment memo …")
    raw_response = client._get(
        f"{client.aim_url}/memos", {"company_id": company_id})
    _dbg(f"GET /aim/memos response type={type(raw_response).__name__}, "
         f"preview={_preview(raw_response)}")

    memos = client._items(raw_response)
    _dbg(f"_items extracted {len(memos)} memo(s)")

    if not memos:
        print("    No memo found.")
        return None

    if opportunity_id:
        matches = [
            m for m in memos
            if str(m.get("opportunity_id",
                         m.get("opportunityId", ""))) == opportunity_id
        ]
        if not matches:
            available = [
                str(m.get("opportunity_id", m.get("opportunityId", "")))
                for m in memos
            ]
            raise ValueError(
                f"No memo found for opportunity_id={opportunity_id}. "
                f"Available opportunity_ids: {available}"
            )
        memo = matches[0]
        print(f"    Selected memo for opportunity {opportunity_id} "
              f"(of {len(memos)} memo(s) for this company).")
    else:
        memo = memos[0]
        if len(memos) > 1:
            print(f"    Warning: company has {len(memos)} memos; using the "
                  f"first one. Pass --opportunity-id to select a specific "
                  f"one.")
    _dbg(f"Selected memo keys: {list(memo.keys())}")

    memo_id = memo.get("id")
    if not memo_id:
        print(f"    Warning: memo list returned but no 'id' found. "
              f"First item keys: {list(memo.keys())}")
        return None

    _dbg(f"memo_id={memo_id}")
    opportunity_id = memo.get("opportunity_id",
                              memo.get("opportunityId", ""))
    _dbg(f"opportunity_id={opportunity_id}")

    available = memo.get("available_field_ids",
                         memo.get("availableFieldIds", []))
    _dbg(f"available_field_ids count={len(available)}")

    # Fetch each field value
    fields: list[dict] = []
    first_field_logged = False
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {
            pool.submit(client.get_memo_field, memo_id, fid): fid
            for fid in MEMO_FIELD_IDS
        }
        for fut in as_completed(futs):
            fid = futs[fut]
            try:
                data = fut.result()
                if not data:
                    _dbg(f"Field {fid}: returned None (404/422)")
                    continue
                if not first_field_logged:
                    _dbg(f"Sample field response ({fid}): {_preview(data)}")
                    first_field_logged = True
                val = _extract_field_value(data)
                fields.append({
                    "field_id": fid,
                    "field_value": val,
                    "change_source": str(data.get(
                        "change_source", data.get("changeSource", ""))),
                    "changed_by": _s(data.get(
                        "changed_by", data.get("changedBy"))),
                    "is_locked": bool(data.get(
                        "is_locked", data.get("isLocked", False))),
                    "reason": _s(data.get("reason")),
                })
            except Exception as exc:
                print(f"    Warning: field {fid}: {exc}")

    _dbg(f"Fetched {len(fields)} fields out of {len(MEMO_FIELD_IDS)} attempted")

    warnings = []
    for w in memo.get("field_warnings", memo.get("fieldWarnings", [])):
        warnings.append({
            "type": str(w.get("type", "")),
            "field_id": str(w.get("field_id", w.get("fieldId", ""))),
            "detail": json.dumps(
                {k: v for k, v in w.items()
                 if k not in ("type", "field_id", "fieldId")}),
        })

    return {
        "id": str(memo_id),
        "company_id": company_id,
        "opportunity_id": str(opportunity_id),
        "available_field_ids": [str(f) for f in available],
        "fields": fields,
        "field_warnings": warnings,
    }


# ── Financial Statements ─────────────────────────────────────────────

def fetch_statement(
    client: HumAPIClient, company_id: str, kind: str,
) -> dict | None:
    print(f"  Fetching {kind} …")
    try:
        raw = (client.get_income_statement(company_id)
               if kind == "income_statement"
               else client.get_balance_sheet(company_id))
    except requests.HTTPError as exc:
        print(f"    Warning: {kind}: {exc}")
        return None

    _dbg(f"{kind} response type={type(raw).__name__}, "
         f"top keys={list(raw.keys()) if isinstance(raw, dict) else 'N/A'}")

    data = raw.get("data", raw) if isinstance(raw, dict) else raw
    if not isinstance(data, dict):
        _dbg(f"{kind}: after unwrap, data is {type(data).__name__}, not dict")
        return None

    _dbg(f"{kind} data keys: {list(data.keys())}")

    accounts = []
    for acct in data.get("accounts", []):
        values = [{
            "period": str(v.get("period", "")),
            "value": float(v["value"]) if v.get("value") is not None else None,
        } for v in acct.get("values", [])]
        accounts.append({
            "id": str(acct.get("id", "")),
            "name": str(acct.get("name", "")),
            "label": str(acct.get("label", "")),
            "values": values,
        })

    return {
        "statement_type": kind,
        "starting_period": _s(data.get("starting_period",
                                       data.get("startingPeriod"))),
        "ending_period": _s(data.get("ending_period",
                                     data.get("endingPeriod"))),
        "data_asset_ids": [
            str(x) for x in data.get(
                "data_assets", data.get("dataAssets", []))],
        "accounts": accounts,
    }


# ── Metrics with Lineage ─────────────────────────────────────────────

def fetch_metrics_with_lineage(
    client: HumAPIClient, company_id: str,
) -> list[dict]:
    print("  Fetching metrics with lineage …")
    try:
        raw = client.get_metrics_with_lineage(company_id, LINEAGE_LABELS)
    except requests.HTTPError as exc:
        print(f"    Warning: metrics lineage: {exc}")
        return []

    _dbg(f"metrics lineage: type={type(raw).__name__}, "
         f"len={len(raw) if isinstance(raw, list) else 'N/A'}")
    if raw and isinstance(raw, list):
        _dbg(f"First metric keys: {list(raw[0].keys())}")
        # Log one lineaged value to see its shape
        first_m = raw[0]
        lvs = first_m.get("lineaged_values", first_m.get("lineagedValues", []))
        if lvs:
            _dbg(f"First lineaged value keys: {list(lvs[0].keys())}")
            _dbg(f"First lineaged value sample: {_preview(lvs[0], 500)}")

    results = []
    for metric in (raw if isinstance(raw, list) else [raw]):
        desc = metric.get("description", {})
        info = metric.get("info", {}).get("derived", {})

        values = []
        for lv in metric.get("lineaged_values",
                             metric.get("lineagedValues", [])):
            lineage = None
            formula = None
            formula_components = None

            expr = lv.get("expr")
            if expr and isinstance(expr, dict):
                comps: list[dict[str, Any]] = []
                formula = _parse_expr(expr, comps)
                if comps:
                    formula_components = json.dumps(comps)
                # For raw (single-Value) metrics, extract direct lineage
                leaf = _first_leaf(expr)
                if leaf:
                    lineage = _make_lineage(leaf.get("meta", {}))

            values.append({
                "period": str(lv.get("period", "")),
                "value": (float(lv["value"])
                          if lv.get("value") is not None else None),
                "lineage": lineage,
                "formula": formula,
                "formula_components": formula_components,
            })

        results.append({
            "label": str(info.get("label", desc.get("label", ""))),
            "name": str(desc.get("name", "")),
            "description": str(desc.get("description", "")),
            "composition": str(desc.get("composition", "")),
            "account_id": _s(info.get("entityId")),
            "values": values,
        })

    return results


# ── Metric Definitions ────────────────────────────────────────────────

def fetch_metric_definitions(client: HumAPIClient) -> list[dict]:
    print("  Fetching metric definitions …")
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {
            pool.submit(client.get_metric_definition, lb): lb
            for lb in DERIVED_METRIC_LABELS
        }
        for fut in as_completed(futs):
            lb = futs[fut]
            try:
                defn = fut.result()
                if not defn:
                    continue
                data = defn.get("data", defn) if isinstance(defn, dict) else defn
                if not isinstance(data, dict):
                    continue
                desc = data.get("description", {})
                expr = data.get("descriptive_expression")
                results.append({
                    "label": str(lb),
                    "name": str(desc.get("name", "")),
                    "composition": str(desc.get("composition", "")),
                    "expression_tree": json.dumps(expr) if expr else None,
                    "component_labels": [
                        str(cl) for cl in data.get("component_labels", [])],
                })
            except Exception as exc:
                print(f"    Warning: definition {lb}: {exc}")

    return results


# ── Files & Lineage ───────────────────────────────────────────────────

def fetch_files_and_lineage(
    client: HumAPIClient, company_id: str,
) -> tuple[list[dict], list[dict]]:
    print("  Fetching files and lineage …")
    files: list[dict] = []
    edges: list[dict] = []

    try:
        raw_response = client._get(
            f"{client.file_url}/files",
            {"company_id": f'in.("{company_id}")', "max_page_size": "999"},
        )
        _dbg(f"GET /file/files response type={type(raw_response).__name__}, "
             f"preview={_preview(raw_response)}")
        raw_files = client._items(raw_response)
        _dbg(f"_items extracted {len(raw_files)} file(s)")
    except requests.HTTPError as exc:
        print(f"    Warning: files: {exc}")
        return files, edges

    if raw_files:
        _dbg(f"First file keys: {list(raw_files[0].keys())}")

    raw_ids: list[str] = []
    for f in (raw_files if isinstance(raw_files, list) else []):
        fid = str(f.get("id", ""))
        meta = f.get("meta")
        files.append({
            "id": fid,
            "name": str(f.get("name", "")),
            "document_type": str(f.get("document_type",
                                       f.get("documentType", ""))),
            "source": str(f.get("source", "")),
            "mime_type": _s(f.get("mime_type", f.get("mimeType"))),
            "size": _s(f.get("size")),
            "company_id": _s(f.get("company_id", f.get("companyId"))),
            "source_connector_type": _s(
                f.get("source_connector_type",
                      f.get("sourceConnectorType"))),
            "created_at": _s(f.get("created_at", f.get("createdAt"))),
            "meta": json.dumps(meta) if meta else None,
        })
        dtype = f.get("document_type", f.get("documentType", ""))
        if dtype == "raw":
            raw_ids.append(fid)

    _dbg(f"Parsed {len(files)} files, {len(raw_ids)} raw files for lineage")

    # Lineage graphs for raw files (limit to avoid excessive calls)
    for fid in raw_ids[:20]:
        try:
            graph = client.get_file_lineage(fid)
            for node in graph.get("graph", []):
                for edge in node.get("outEdges",
                                     node.get("out_edges", [])):
                    edges.append({
                        "origin_file_id": str(edge.get("origin", "")),
                        "destination_file_id": str(
                            edge.get("destination", "")),
                        "transformation_type": str(
                            edge.get("transformation_type",
                                     edge.get("transformationType", ""))),
                    })
        except Exception:
            pass

    return files, edges


# ── Labeled Accounts ──────────────────────────────────────────────────

def fetch_labeled_accounts(
    client: HumAPIClient, company_id: str,
) -> list[dict]:
    print("  Fetching labeled accounts …")
    try:
        raw_response = client._get(
            f"{client.data_assoc_url}/accounts",
            {"company_id": f'in.("{company_id}")'},
        )
        _dbg(f"GET /data-association/accounts response type="
             f"{type(raw_response).__name__}, "
             f"preview={_preview(raw_response)}")
        raw = client._items(raw_response)
        _dbg(f"_items extracted {len(raw)} account(s)")
    except requests.HTTPError as exc:
        print(f"    Warning: DA accounts: {exc}")
        return []

    if raw:
        _dbg(f"First account keys: {list(raw[0].keys())}")

    results = []
    for acct in (raw if isinstance(raw, list) else []):
        identifiers = []
        for ident in acct.get("identifiers", []):
            identifiers.append({
                "account_name": str(ident.get(
                    "account_name", ident.get("accountName", ""))),
                "identifier_source": str(ident.get(
                    "identifier_source", ident.get("identifierSource", ""))),
                "first_seen_at_file": _s(ident.get(
                    "first_seen_at_file", ident.get("firstSeenAtFile"))),
                "connector_id": _s(ident.get(
                    "connector_id", ident.get("connectorId"))),
            })
        results.append({
            "id": str(acct.get("id", "")),
            "account_name": str(acct.get(
                "account_name", acct.get("accountName", ""))),
            "label": str(acct.get("label", "")),
            "label_source": _s(acct.get(
                "label_source", acct.get("labelSource"))),
            "iso_currency_code": _s(acct.get(
                "iso_currency_code", acct.get("isoCurrencyCode"))),
            "identifiers": identifiers,
        })

    return results


# ── Credit Box Results ────────────────────────────────────────────────

def fetch_credit_box_results(
    client: HumAPIClient, opportunity_id: str,
) -> list[dict]:
    print("  Fetching credit box results …")
    if not opportunity_id:
        _dbg("No opportunity_id — skipping credit boxes")
        return []

    _dbg(f"opportunity_id={opportunity_id}")

    raw = client.get_credit_box_results(opportunity_id)
    _dbg(f"Credit box response type={type(raw).__name__}, "
         f"preview={_preview(raw)}")

    details_key = ("credit_box_result_details"
                   if "credit_box_result_details" in raw
                   else "creditBoxResultDetails")
    details = raw.get(details_key, [])
    _dbg(f"Found {len(details)} credit box result detail(s) "
         f"(key='{details_key}')")
    if details:
        _dbg(f"First detail keys: {list(details[0].keys())}")

    results = []
    for detail in details:
        detail_blocks = []
        for block in detail.get("details", []):
            if not isinstance(block, dict):
                continue

            criteria = []
            for crit in block.get("details", []):
                if not isinstance(crit, dict):
                    continue
                raw_score = crit.get("credit_box_score",
                                     crit.get("creditBoxScore"))
                raw_best = crit.get("credit_box_best_possible_score",
                                    crit.get("creditBoxBestPossibleScore"))
                raw_norm = crit.get("credit_box_normalized_score",
                                    crit.get("creditBoxNormalizedScore"))
                criteria.append({
                    "feature_name": str(crit.get(
                        "feature_name", crit.get("featureName", ""))),
                    "operator": _s(crit.get("operator")),
                    "opportunity_value": _s(crit.get(
                        "opportunity_value",
                        crit.get("opportunityValue"))),
                    "credit_box_value": _s(crit.get(
                        "credit_box_value",
                        crit.get("creditBoxValue"))),
                    "score": float(raw_score) if raw_score is not None else None,
                    "best_possible_score": (
                        float(raw_best) if raw_best is not None else None),
                    "normalized_score": (
                        float(raw_norm) if raw_norm is not None else None),
                    "comment": _s(crit.get("comment")),
                })

            def _flt(key: str, camel: str) -> float | None:
                v = block.get(key, block.get(camel))
                return float(v) if v is not None else None

            detail_blocks.append({
                "score_combo_operator": _s(block.get(
                    "score_combo_operator",
                    block.get("scoreComboOperator"))),
                "comment": _s(block.get("comment")),
                "block_scores": _flt("block_scores", "blockScores"),
                "block_ideal_scores": _flt(
                    "block_ideal_scores", "blockIdealScores"),
                "block_best_possible_scores": _flt(
                    "block_best_possible_scores",
                    "blockBestPossibleScores"),
                "normalized_scores": _flt(
                    "normalized_scores", "normalizedScores"),
                "block_value_type": _s(block.get(
                    "block_value_type", block.get("blockValueType"))),
                "criteria": criteria,
            })

        results.append({
            "credit_box_id": str(detail.get(
                "credit_box_id", detail.get("creditBoxId", ""))),
            "credit_box_name": str(detail.get(
                "credit_box_name", detail.get("creditBoxName", ""))),
            "sfdc_opportunity_id": _s(detail.get(
                "sfdc_opportunity_id",
                detail.get("sfdcOpportunityId"))),
            "score": float(detail.get("score", 0)),
            "created_at": _s(detail.get(
                "created_at", detail.get("createdAt"))),
            "updated_at": _s(detail.get(
                "updated_at", detail.get("updatedAt"))),
            "detail_blocks": detail_blocks,
        })

    return results


# ── Data Association Files ────────────────────────────────────────────

def fetch_da_files(
    client: HumAPIClient, company_id: str,
) -> list[dict]:
    print("  Fetching data-association files …")
    try:
        raw_response = client._get(
            f"{client.data_assoc_url}/files",
            {"company_id": f'in.("{company_id}")'},
        )
        _dbg(f"GET /data-association/files response type="
             f"{type(raw_response).__name__}, "
             f"preview={_preview(raw_response)}")
        raw = client._items(raw_response)
        _dbg(f"_items extracted {len(raw)} DA file(s)")
    except requests.HTTPError as exc:
        print(f"    Warning: DA files: {exc}")
        _dbg(f"DA files HTTP error: {exc.response.status_code if exc.response else 'no response'} "
             f"body={exc.response.text[:300] if exc.response else 'N/A'}")
        return []

    if raw:
        _dbg(f"First DA file keys: {list(raw[0].keys())}")

    results = []
    for f in (raw if isinstance(raw, list) else []):
        meta = f.get("meta", {}) or {}
        raw_conn = meta.get("raw_connector",
                            meta.get("rawConnector", {})) or {}
        results.append({
            "id": str(f.get("id", "")),
            "name": str(f.get("name", "")),
            "document_type": str(f.get(
                "document_type", f.get("documentType", ""))),
            "document_kind": _s(f.get(
                "document_kind", f.get("documentKind"))),
            "source_type": _s(f.get(
                "source_type", f.get("sourceType"))),
            "produced_from_file": _s(f.get(
                "produced_from_file", f.get("producedFromFile"))),
            "extraction_result_id": _s(meta.get(
                "extraction_result_id",
                meta.get("extractionResultId"))),
            "raw_source": _s(meta.get(
                "raw_source", meta.get("rawSource"))),
            "connector_kind": _s(raw_conn.get("kind")),
            "created_at": _s(f.get(
                "created_at", f.get("createdAt"))),
        })

    return results
