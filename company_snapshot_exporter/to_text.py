"""Convert a CompanySnapshot Avro file to a richly annotated text file.

Produces a structured markdown-like document that preserves all data and
embeds doc annotations from the Avro schema so an LLM can interpret every
field without external documentation.
"""

from __future__ import annotations

import argparse
import json
import sys
from io import StringIO
from pathlib import Path
from typing import Any

import fastavro

from .schema import SCHEMA


# ---------------------------------------------------------------------------
# Schema doc extraction
# ---------------------------------------------------------------------------

def _build_doc_index(schema: dict) -> dict[str, str]:
    """Walk the Avro schema and build a map of dotted-path -> doc string."""
    index: dict[str, str] = {}

    def _walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            doc = node.get("doc")
            name = node.get("name", "")
            current = f"{path}.{name}" if path and name else (name or path)
            if doc:
                index[current] = doc
            for key in ("fields", "items", "type"):
                child = node.get(key)
                if child is not None:
                    _walk(child, current if key == "fields" else path)
        elif isinstance(node, list):
            for item in node:
                _walk(item, path)

    _walk(schema, "")
    return index


DOCS = _build_doc_index(SCHEMA)


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

class TextRenderer:
    """Builds the text output incrementally."""

    def __init__(self) -> None:
        self._buf = StringIO()
        self._indent = 0

    def line(self, text: str = "") -> None:
        self._buf.write(text + "\n")

    def blank(self) -> None:
        self.line()

    def heading(self, level: int, text: str) -> None:
        self.blank()
        self.line("#" * level + " " + text)
        self.blank()

    def doc(self, key: str) -> None:
        d = DOCS.get(key)
        if d:
            self.line(f"> {d}")
            self.blank()

    def field(self, label: str, value: Any) -> None:
        if value is None:
            return
        self.line(f"- **{label}**: {value}")

    def table(self, headers: list[str], rows: list[list[str]]) -> None:
        if not rows:
            self.line("_(no data)_")
            return
        self.line("| " + " | ".join(headers) + " |")
        self.line("| " + " | ".join("---" for _ in headers) + " |")
        for row in rows:
            self.line("| " + " | ".join(str(c) for c in row) + " |")
        self.blank()

    def result(self) -> str:
        return self._buf.getvalue()


# ---------------------------------------------------------------------------
# Section renderers
# ---------------------------------------------------------------------------

def _render_metadata(r: TextRenderer, meta: dict) -> None:
    r.heading(1, "Company Snapshot")
    r.doc("CompanySnapshot")
    r.field("Company ID", meta["company_id"])
    r.field("Snapshot Timestamp", meta["snapshot_timestamp"])
    r.field("Schema Version", meta["schema_version"])


def _render_memo(r: TextRenderer, memo: dict | None) -> None:
    r.heading(2, "Investment Memo")
    r.doc("InvestmentMemo")

    if not memo:
        r.line("_(no memo for this company)_")
        return

    r.field("Memo ID", memo["id"])
    r.field("Opportunity ID (SFDC)", memo["opportunity_id"])
    r.field("Available Fields", len(memo["available_field_ids"]))
    r.blank()

    # Group fields by prefix
    fields_by_group: dict[str, list[dict]] = {}
    for f in memo.get("fields", []):
        prefix = f["field_id"].split(".")[0]
        fields_by_group.setdefault(prefix, []).append(f)

    for group, fields in sorted(fields_by_group.items()):
        r.heading(3, f"Memo Fields: {group}")
        for f in sorted(fields, key=lambda x: x["field_id"]):
            val = f["field_value"]
            source = f["change_source"]
            locked = " [LOCKED]" if f["is_locked"] else ""
            r.line(f"**{f['field_id']}** (source: {source}{locked})")
            if isinstance(val, str) and len(val) > 120:
                r.blank()
                r.line(val)
            elif val is not None:
                r.line(f"  Value: {val}")
            else:
                r.line("  Value: _(not set)_")
            r.blank()

    if memo.get("field_warnings"):
        r.heading(3, "Field Warnings")
        for w in memo["field_warnings"]:
            r.line(f"- **{w['field_id']}**: {w['type']}"
                   f"{' — ' + w['detail'] if w.get('detail') else ''}")


def _render_statement(
    r: TextRenderer, stmt: dict | None, title: str,
) -> None:
    r.heading(2, title)
    r.doc("FinancialStatement")

    if not stmt:
        r.line("_(not available)_")
        return

    r.field("Period Range", f"{stmt.get('starting_period')} to "
            f"{stmt.get('ending_period')}")
    r.field("Data Asset Files", len(stmt.get("data_asset_ids", [])))
    r.blank()

    accounts = stmt.get("accounts", [])
    if not accounts:
        return

    # Find all periods across all accounts
    all_periods: set[str] = set()
    for acct in accounts:
        for v in acct.get("values", []):
            all_periods.add(v["period"])
    periods = sorted(all_periods)

    # Show a compact table: last 12 periods max for readability
    display_periods = periods[-12:] if len(periods) > 12 else periods
    truncated = len(periods) > 12

    if truncated:
        r.line(f"_Showing last 12 of {len(periods)} periods._")
        r.blank()

    headers = ["Account", "Label"] + display_periods
    rows = []
    for acct in accounts:
        val_map = {v["period"]: v["value"] for v in acct.get("values", [])}
        row = [acct["name"], acct["label"]]
        for p in display_periods:
            v = val_map.get(p)
            row.append(f"{v:,.2f}" if v is not None else "")
        rows.append(row)

    r.table(headers, rows)


def _render_metrics_lineage(r: TextRenderer, metrics: list[dict]) -> None:
    r.heading(2, "Financial Metrics with Lineage")
    r.doc("MetricWithLineage")

    if not metrics:
        r.line("_(no metrics)_")
        return

    for m in metrics:
        r.heading(3, f"{m['name']} ({m['label']})")
        r.field("Composition", m["composition"])
        r.field("Description", m["description"])
        if m.get("account_id"):
            r.field("Source Account ID", m["account_id"])
        r.blank()

        values = m.get("values", [])
        if not values:
            continue

        # Value summary table (last 12 periods)
        display = values[-12:]
        headers = ["Period", "Value", "Formula"]
        rows = []
        for v in display:
            rows.append([
                v["period"],
                f"{v['value']:,.2f}" if v.get("value") is not None else "",
                v.get("formula", "") or "",
            ])
        r.table(headers, rows)

        # Detailed lineage for each period that has components
        has_any_lineage = any(
            v.get("formula_components") or v.get("lineage")
            for v in display)
        if has_any_lineage:
            r.line("**Lineage detail (per period):**")
            r.blank()
            for v in display:
                val_str = (f"{v['value']:,.2f}"
                           if v.get("value") is not None else "?")
                r.line(f"_{v['period']}_ = {val_str}")

                # If there are formula components, show each one
                if v.get("formula_components"):
                    try:
                        comps = json.loads(v["formula_components"])
                        if v.get("formula"):
                            r.line(f"  Formula: {v['formula']}")
                        for c in comps:
                            val = c.get("value")
                            val_s = f"{val:,.2f}" if val is not None else "?"
                            parts = [f"{c.get('ref', '?')} = {val_s}"]
                            if c.get("account_id"):
                                parts.append(
                                    f"account: {c['account_id']}")
                            if c.get("data_asset_id"):
                                parts.append(
                                    f"file: {c['data_asset_id']}")
                            if c.get("orig_period"):
                                parts.append(
                                    f"period: {c['orig_period']}")
                            if c.get("loc"):
                                parts.append(f"cell: {c['loc']}")
                            r.line(f"  - {' | '.join(parts)}")
                    except (json.JSONDecodeError, TypeError):
                        pass
                # Single-value lineage (raw metrics)
                elif v.get("lineage"):
                    lin = v["lineage"]
                    r.line(f"  Source: account={lin['account_id']} | "
                           f"file={lin['data_asset_id']} | "
                           f"period={lin.get('orig_period', '')} | "
                           f"cell={lin.get('loc', '')}")
                r.blank()


def _render_metric_definitions(r: TextRenderer, defs: list[dict]) -> None:
    r.heading(2, "Metric Definitions (Formula Catalogue)")
    r.doc("MetricDefinition")

    if not defs:
        r.line("_(no definitions)_")
        return

    for d in sorted(defs, key=lambda x: x["label"]):
        r.line(f"**{d['label']}** ({d['name']}) — {d['composition']}")
        if d.get("component_labels"):
            r.line(f"  Components: {', '.join(d['component_labels'])}")
        if d.get("expression_tree"):
            try:
                tree = json.loads(d["expression_tree"])
                r.line(f"  Expression: {json.dumps(tree, separators=(',', ':'))[:200]}")
            except (json.JSONDecodeError, TypeError):
                pass
        r.blank()


def _render_files(
    r: TextRenderer, files: list[dict], edges: list[dict],
) -> None:
    r.heading(2, "Files")
    r.doc("FileRecord")

    if not files:
        r.line("_(no files)_")
        return

    headers = ["ID", "Name", "Type", "Source", "Connector", "Size", "Created"]
    rows = []
    for f in sorted(files, key=lambda x: x.get("created_at") or ""):
        rows.append([
            f["id"][:12] + "…",
            f["name"][:60] + ("…" if len(f["name"]) > 60 else ""),
            f["document_type"],
            f["source"],
            f.get("source_connector_type") or "",
            f.get("size") or "",
            (f.get("created_at") or "")[:10],
        ])
    r.table(headers, rows)

    if edges:
        r.heading(3, "File Lineage (Transformation Edges)")
        r.doc("FileLineageEdge")
        headers = ["Origin", "Destination", "Transformation"]
        rows = []
        for e in edges:
            rows.append([
                e["origin_file_id"][:16] + "…",
                e["destination_file_id"][:16] + "…",
                e["transformation_type"],
            ])
        r.table(headers, rows)


def _render_labeled_accounts(r: TextRenderer, accounts: list[dict]) -> None:
    r.heading(2, "Labeled Accounts")
    r.doc("LabeledAccount")

    if not accounts:
        r.line("_(no accounts)_")
        return

    headers = ["Account Name", "Label", "Source", "Currency"]
    rows = []
    for a in sorted(accounts, key=lambda x: x["label"]):
        rows.append([
            a["account_name"],
            a["label"],
            a.get("label_source") or "",
            a.get("iso_currency_code") or "",
        ])
    r.table(headers, rows)


def _render_credit_boxes(r: TextRenderer, results: list[dict]) -> None:
    r.heading(2, "Credit Box Results")
    r.doc("CreditBoxResult")

    if not results:
        r.line("_(no credit box results)_")
        return

    for cb in results:
        r.heading(3, f"{cb['credit_box_name']} (Score: {cb['score']})")
        r.field("Credit Box ID", cb["credit_box_id"])
        r.field("SFDC Opportunity", cb.get("sfdc_opportunity_id"))
        r.field("Last Run", cb.get("updated_at") or cb.get("created_at"))
        r.blank()

        for block in cb.get("detail_blocks", []):
            block_label = block.get("comment") or block.get("block_value_type") or "Block"
            block_score = block.get("block_scores")
            block_best = block.get("block_best_possible_scores")
            score_str = ""
            if block_score is not None:
                score_str = f" — Score: {block_score}"
                if block_best is not None:
                    score_str += f" / {block_best}"
            r.line(f"**{block_label}**{score_str}")

            criteria = block.get("criteria", [])
            if criteria:
                headers = ["Feature", "Operator", "Company Value",
                           "Threshold", "Score", "Best", "Comment"]
                rows = []
                for c in criteria:
                    rows.append([
                        c["feature_name"],
                        c.get("operator") or "",
                        c.get("opportunity_value") or "",
                        c.get("credit_box_value") or "",
                        f"{c['score']:.1f}" if c.get("score") is not None else "",
                        f"{c['best_possible_score']:.1f}" if c.get("best_possible_score") is not None else "",
                        c.get("comment") or "",
                    ])
                r.table(headers, rows)


def _render_da_files(r: TextRenderer, files: list[dict]) -> None:
    r.heading(2, "Data Association Pipeline Files")
    r.doc("DataAssociationFile")

    if not files:
        r.line("_(no files)_")
        return

    headers = ["Name", "Type", "Kind", "Source", "Connector",
               "Produced From", "Created"]
    rows = []
    for f in sorted(files, key=lambda x: x.get("created_at") or ""):
        rows.append([
            f["name"][:50] + ("…" if len(f["name"]) > 50 else ""),
            f["document_type"],
            f.get("document_kind") or "",
            f.get("source_type") or "",
            f.get("connector_kind") or "",
            (f.get("produced_from_file") or "")[:12] + "…"
            if f.get("produced_from_file") else "",
            (f.get("created_at") or "")[:10],
        ])
    r.table(headers, rows)


# ---------------------------------------------------------------------------
# Main conversion
# ---------------------------------------------------------------------------

def avro_to_text(record: dict) -> str:
    """Convert a deserialized CompanySnapshot record to annotated text."""
    r = TextRenderer()

    _render_metadata(r, record["metadata"])
    _render_memo(r, record.get("memo"))
    _render_statement(r, record.get("income_statement"), "Income Statement")
    _render_statement(r, record.get("balance_sheet"), "Balance Sheet")
    _render_metrics_lineage(r, record.get("metrics_with_lineage", []))
    _render_metric_definitions(r, record.get("metric_definitions", []))
    _render_files(r, record.get("files", []), record.get("file_lineage", []))
    _render_labeled_accounts(r, record.get("labeled_accounts", []))
    _render_credit_boxes(r, record.get("credit_box_results", []))
    _render_da_files(r, record.get("data_association_files", []))

    return r.result()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert a CompanySnapshot Avro file to annotated text "
                    "for LLM consumption.",
    )
    parser.add_argument("avro_file", help="Path to the .avro file.")
    parser.add_argument(
        "-o", "--output",
        help="Output .txt path. Defaults to same name with .txt extension.",
    )
    args = parser.parse_args()

    avro_path = Path(args.avro_file)
    if not avro_path.exists():
        print(f"Error: {avro_path} not found.", file=sys.stderr)
        sys.exit(1)

    with open(avro_path, "rb") as f:
        reader = fastavro.reader(f)
        records = list(reader)

    if not records:
        print("Error: Avro file contains no records.", file=sys.stderr)
        sys.exit(1)

    text = avro_to_text(records[0])

    out_path = Path(args.output) if args.output else avro_path.with_suffix(".txt")
    out_path.write_text(text, encoding="utf-8")
    print(f"Written to {out_path} ({len(text):,} characters)")
