"""Generate a professional investment memo PDF from a CompanySnapshot Avro file."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import fastavro
from fpdf import FPDF

# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
DARK = (30, 36, 50)
ACCENT = (0, 82, 136)
LIGHT_BG = (245, 247, 250)
WHITE = (255, 255, 255)
RED = (180, 40, 40)
GREEN = (30, 120, 60)
GREY = (120, 120, 120)
TABLE_HEADER_BG = (0, 82, 136)
TABLE_HEADER_FG = (255, 255, 255)
TABLE_ALT_BG = (240, 244, 248)


class MemoPDF(FPDF):
    """Custom PDF with headers/footers for the investment memo."""

    def __init__(self, company_name: str, **kwargs: Any):
        super().__init__(**kwargs)
        self.company_name = company_name
        self.set_auto_page_break(auto=True, margin=20)

    def header(self) -> None:
        if self.page_no() == 1:
            return  # Title page has custom header
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(*GREY)
        self.cell(0, 8, f"CONFIDENTIAL | {self.company_name} | Investment Memo", align="C")
        self.ln(12)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(*GREY)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")

    # ── helpers ───────────────────────────────────────────────────────

    def section_heading(self, num: int, title: str) -> None:
        self.ln(4)
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(*ACCENT)
        self.cell(0, 10, f"{num}. {title}", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*ACCENT)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def sub_heading(self, title: str) -> None:
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(*DARK)
        self.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def body_text(self, text: str) -> None:
        self.set_font("Helvetica", "", 10)
        self.set_text_color(*DARK)
        self.multi_cell(0, 5, text)
        self.ln(2)

    def bold_text(self, text: str) -> None:
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(*DARK)
        self.multi_cell(0, 5, text)
        self.ln(1)

    def kv_line(self, key: str, value: str) -> None:
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(*DARK)
        w_key = 55
        self.cell(w_key, 6, key, new_x="END")
        self.set_font("Helvetica", "", 10)
        self.cell(0, 6, value, new_x="LMARGIN", new_y="NEXT")

    def add_table(self, headers: list[str], rows: list[list[str]],
                  col_widths: list[float] | None = None,
                  align: list[str] | None = None) -> None:
        if not col_widths:
            usable = self.w - self.l_margin - self.r_margin
            col_widths = [usable / len(headers)] * len(headers)
        if not align:
            align = ["L"] * len(headers)

        # Header
        self.set_font("Helvetica", "B", 8)
        self.set_fill_color(*TABLE_HEADER_BG)
        self.set_text_color(*TABLE_HEADER_FG)
        for i, h in enumerate(headers):
            self.cell(col_widths[i], 7, h, border=1, fill=True, align=align[i])
        self.ln()

        # Rows
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*DARK)
        for r_idx, row in enumerate(rows):
            if r_idx % 2 == 1:
                self.set_fill_color(*TABLE_ALT_BG)
                fill = True
            else:
                self.set_fill_color(*WHITE)
                fill = True
            # Check page break
            if self.get_y() + 6 > self.h - 25:
                self.add_page()
            for i, cell_val in enumerate(row):
                self.cell(col_widths[i], 6, cell_val, border=1,
                          fill=fill, align=align[i])
            self.ln()
        self.ln(3)

    def recommendation_box(self, text: str, is_decline: bool = True) -> None:
        self.ln(2)
        bg = (255, 235, 235) if is_decline else (230, 255, 235)
        border_color = RED if is_decline else GREEN
        self.set_fill_color(*bg)
        self.set_draw_color(*border_color)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(*border_color)
        x = self.l_margin
        y = self.get_y()
        w = self.w - self.l_margin - self.r_margin
        self.rect(x, y, w, 12, style="DF")
        self.set_xy(x, y + 2)
        self.cell(w, 8, text, align="C")
        self.ln(16)


# ---------------------------------------------------------------------------
# Data extraction helpers
# ---------------------------------------------------------------------------

def _vals(metrics: dict, label: str) -> dict[str, float]:
    m = metrics.get(label)
    if not m:
        return {}
    return {v["period"]: v["value"] for v in m["values"] if v["value"] is not None}


def _annual_sum(d: dict, year: int) -> float:
    return sum(d.get(f"{year}-{m:02d}", 0) for m in range(1, 13))


def _l12m_sum(d: dict) -> float:
    periods = [f"2025-{m:02d}" for m in range(4, 13)] + [f"2026-{m:02d}" for m in range(1, 4)]
    return sum(d.get(p, 0) for p in periods)


def _q_sum(d: dict, year: int, q: int) -> float:
    months = {1: [1, 2, 3], 2: [4, 5, 6], 3: [7, 8, 9], 4: [10, 11, 12]}[q]
    return sum(d.get(f"{year}-{m:02d}", 0) for m in months)


def _fmt(n: float, prefix: str = "$") -> str:
    if abs(n) >= 1e6:
        return f"{prefix}{n / 1e6:,.1f}M"
    elif abs(n) >= 1e3:
        return f"{prefix}{n / 1e3:,.0f}K"
    return f"{prefix}{n:,.0f}"


def _pct(n: float) -> str:
    return f"{n * 100:.1f}%"


# ---------------------------------------------------------------------------
# PDF generation
# ---------------------------------------------------------------------------

def generate_memo_pdf(avro_path: Path, output_path: Path) -> None:
    with open(avro_path, "rb") as f:
        rec = list(fastavro.reader(f))[0]

    memo = rec.get("memo")
    fields = {}
    if memo:
        for fld in memo.get("fields", []):
            fields[fld["field_id"]] = fld["field_value"]

    metrics = {m["label"]: m for m in rec.get("metrics_with_lineage", [])}
    rev = _vals(metrics, "revenues")
    ebitda_v = _vals(metrics, "ebitda")
    gp = _vals(metrics, "gross_profit")
    ni = _vals(metrics, "net_income")
    cash = _vals(metrics, "current_assets.cash_and_cash_equivalents")
    debt_st = _vals(metrics, "current_liabilities.debt")
    debt_lt = _vals(metrics, "noncurrent_liabilities.longterm_debt")

    company_name = str(fields.get("organization.name", "Unknown Company"))
    check_size = fields.get("deal.check_size", 0)
    capital_product = str(fields.get("deal.capital_product", ""))
    use_of_proceeds = str(fields.get("deal.use_of_proceeds", ""))
    hq = str(fields.get("organization.headquarters", ""))
    funnel_stage = str(fields.get("deal.funnel_stage.hum", ""))

    # Computed values
    r_l12m = _l12m_sum(rev)
    e_l12m = _l12m_sum(ebitda_v)
    gp_l12m = _l12m_sum(gp)
    ni_l12m = _l12m_sum(ni)

    latest = "2026-03"
    total_debt = (debt_st.get(latest, 0) or 0) + (debt_lt.get(latest, 0) or 0)
    cash_latest = cash.get(latest, 0) or 0
    net_debt = total_debt - cash_latest

    # Interest expense from IS
    l12m_interest = 0.0
    if rec.get("income_statement"):
        for a in rec["income_statement"]["accounts"]:
            if "interest" in a["name"].lower() and a["label"].startswith("financing"):
                l12m_interest += sum(v["value"] or 0 for v in a["values"][-12:])

    # ── Build PDF ─────────────────────────────────────────────────────

    pdf = MemoPDF(company_name=company_name, orientation="P",
                  unit="mm", format="letter")
    pdf.alias_nb_pages()
    pdf.set_margins(18, 15, 18)

    # ── Title Page ────────────────────────────────────────────────────

    pdf.add_page()
    pdf.ln(40)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(*GREY)
    pdf.cell(0, 8, "CONFIDENTIAL", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_text_color(*DARK)
    pdf.cell(0, 12, "INVESTMENT COMMITTEE", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 12, "MEMORANDUM", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)
    pdf.set_draw_color(*ACCENT)
    mid = pdf.w / 2
    pdf.line(mid - 30, pdf.get_y(), mid + 30, pdf.get_y())
    pdf.ln(10)
    pdf.set_font("Helvetica", "", 13)
    pdf.set_text_color(*ACCENT)
    pdf.cell(0, 8, company_name, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(*DARK)
    pdf.cell(0, 8, f"{_fmt(check_size)} {capital_product} Facility",
             align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(20)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*GREY)
    pdf.cell(0, 6, "Prepared for: Head of Private Credit", align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, "Prepared by: Investment Analyst", align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Date: April 14, 2026", align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Source: Hum Capital Data Snapshot", align="C",
             new_x="LMARGIN", new_y="NEXT")

    pdf.recommendation_box(f"RECOMMENDATION: DECLINE", is_decline=True)

    # ── Section 1: Executive Summary ──────────────────────────────────

    pdf.add_page()
    pdf.section_heading(1, "Executive Summary")
    pdf.body_text(
        f"We are reviewing a request for a {_fmt(check_size)} cash flow lending facility for "
        f"{company_name}, a U.S.-based sports nutrition and wellness company headquartered in "
        f"{hq}. The company operates a hybrid DTC e-commerce and retail distribution model "
        f"across the US, UK, and Canada."
    )
    pdf.body_text(
        f"The credit profile presents significant quantitative red flags. While the company has "
        f"achieved L12M EBITDA of {_fmt(e_l12m)} (a {_pct(e_l12m / r_l12m)} margin), it carries "
        f"{_fmt(total_debt)} in total debt, resulting in 12.1x Debt/EBITDA leverage. Pro forma "
        f"leverage with the requested facility would reach 16.6x. The company's L12M interest "
        f"expense of {_fmt(l12m_interest)} exceeds EBITDA, yielding a DSCR of "
        f"{e_l12m / l12m_interest:.2f}x. All four Hum credit boxes scored this deal at 0.0."
    )
    pdf.body_text(
        f"CRM Status: {funnel_stage}. This memo documents the quantitative basis."
    )

    # ── Section 2: Transaction Overview ───────────────────────────────

    pdf.section_heading(2, "Transaction Overview")
    pdf.kv_line("Borrower:", company_name)
    pdf.kv_line("Headquarters:", hq)
    pdf.kv_line("Industry:", "Retail Trade (NAICS 44-45) - Sports Nutrition")
    pdf.kv_line("Product:", capital_product)
    pdf.kv_line("Check Size:", _fmt(check_size))
    pdf.kv_line("Use of Proceeds:", use_of_proceeds.replace(";", " + ").replace("_", " ").title())
    pdf.kv_line("Target Close:", str(fields.get("deal.close_date.target", ""))[:10])
    pdf.kv_line("Origination Fee:", _fmt(fields.get("deal.origination_fee", 0)))
    pdf.kv_line("CRM Stage:", funnel_stage)

    # ── Section 3: Financial Performance ──────────────────────────────

    pdf.section_heading(3, "Financial Performance")
    pdf.body_text(
        "Source: Hum Finance Service. 49 months of data (Mar 2022 - Mar 2026), "
        "277 labeled accounts from NetSuite, lineage-verified to source cells."
    )

    pdf.sub_heading("Annual P&L Summary")
    headers = ["Period", "Revenue", "Gross Profit", "GM%", "EBITDA", "EBITDA%", "Net Income"]
    widths = [28, 25, 25, 16, 25, 18, 25]
    aligns = ["L", "R", "R", "R", "R", "R", "R"]
    rows = []
    for yr in [2023, 2024, 2025]:
        r = _annual_sum(rev, yr)
        g = _annual_sum(gp, yr)
        e = _annual_sum(ebitda_v, yr)
        n = _annual_sum(ni, yr)
        rows.append([str(yr), _fmt(r), _fmt(g), _pct(g / r), _fmt(e), _pct(e / r), _fmt(n)])
    rows.append([
        "L12M", _fmt(r_l12m), _fmt(gp_l12m), _pct(gp_l12m / r_l12m),
        _fmt(e_l12m), _pct(e_l12m / r_l12m), _fmt(ni_l12m),
    ])
    pdf.add_table(headers, rows, widths, aligns)

    pdf.body_text(
        f"Revenue collapsed 44% from $44.8M (2023) to $24.9M (2024) and has not recovered. "
        f"L12M revenue is {_fmt(r_l12m)}. However, gross margin expanded from 44.5% to 54.0% "
        f"through COGS rationalization, and opex was cut from ~$2.0M/mo to ~$1.0M/mo, "
        f"enabling the company to reach EBITDA breakeven in 2024 and post "
        f"{_fmt(e_l12m)} L12M EBITDA."
    )

    pdf.sub_heading("Quarterly Revenue Trend")
    q_headers = ["Quarter", "Revenue", "QoQ"]
    q_widths = [30, 30, 30]
    q_aligns = ["L", "R", "R"]
    q_rows = []
    prev_q = 0.0
    for yr in [2024, 2025]:
        for q in [1, 2, 3, 4]:
            qs = _q_sum(rev, yr, q)
            qoq = f"{(qs / prev_q - 1) * 100:+.1f}%" if prev_q > 0 else "-"
            q_rows.append([f"{yr} Q{q}", _fmt(qs), qoq])
            prev_q = qs
    qs_26q1 = _q_sum(rev, 2026, 1)
    q_rows.append(["2026 Q1", _fmt(qs_26q1), f"{(qs_26q1 / prev_q - 1) * 100:+.1f}%"])
    pdf.add_table(q_headers, q_rows, q_widths, q_aligns)

    pdf.body_text(
        f"2026 Q1 revenue of {_fmt(qs_26q1)} is the lowest quarterly figure in the dataset, "
        f"suggesting continued contraction rather than stabilization."
    )

    pdf.sub_heading("Monthly EBITDA (Last 12 Months)")
    e_headers = ["Month", "EBITDA", "Margin"]
    e_widths = [25, 30, 20]
    e_aligns = ["L", "R", "R"]
    e_rows = []
    periods_12 = [f"2025-{m:02d}" for m in range(4, 13)] + [f"2026-{m:02d}" for m in range(1, 4)]
    for p in periods_12:
        ev = ebitda_v.get(p, 0)
        rv = rev.get(p, 1)
        e_rows.append([p, _fmt(ev), _pct(ev / rv) if rv else "-"])
    pdf.add_table(e_headers, e_rows, e_widths, e_aligns)

    # ── Section 4: Balance Sheet & Debt Stack ─────────────────────────

    pdf.section_heading(4, "Balance Sheet & Debt Stack (March 2026)")

    pdf.sub_heading("Capital Structure")
    bs_headers = ["Item", "Amount"]
    bs_widths = [60, 40]
    bs_aligns = ["L", "R"]
    bs_rows = [
        ["Cash & Equivalents", _fmt(cash_latest)],
        ["Net Receivables", _fmt(_vals(metrics, "current_assets.net_receivables").get(latest, 0))],
        ["Current Debt", _fmt(debt_st.get(latest, 0))],
        ["Long-Term Debt", _fmt(debt_lt.get(latest, 0))],
        ["Total Debt", _fmt(total_debt)],
        ["Net Debt", _fmt(net_debt)],
    ]
    pdf.add_table(bs_headers, bs_rows, bs_widths, bs_aligns)

    # Lender stack from BS accounts
    pdf.sub_heading("Identified Lenders (from Balance Sheet)")
    if rec.get("balance_sheet"):
        lender_rows = []
        for a in sorted(rec["balance_sheet"]["accounts"],
                        key=lambda x: abs(x["values"][-1]["value"] or 0) if x["values"] else 0,
                        reverse=True):
            label = a["label"]
            if ("debt" in label or label == "current_liabilities.other_liabilities") and a["values"]:
                latest_val = a["values"][-1]["value"]
                if latest_val and abs(latest_val) > 100_000:
                    lender_rows.append([a["name"][:35], a["label"][:25], _fmt(latest_val)])
        if lender_rows:
            pdf.add_table(["Lender / Account", "Category", "Balance"],
                          lender_rows[:12], [55, 45, 35], ["L", "L", "R"])

    pdf.body_text(
        "The debt stack includes at least 8 distinct lenders including Prinova ($7.0M), "
        "Assembled Brands, Kickfurther (inventory crowdfunding), Webfunder, Shopify Capital, "
        "and NewCo Capital Group. The presence of MCA and revenue-advance products indicates "
        "the company has exhausted traditional lending channels. Accrued interest of $1.5M "
        "suggests some instruments may be on PIK or deferred-interest terms."
    )

    # ── Section 5: Leverage & Coverage ────────────────────────────────

    pdf.section_heading(5, "Leverage & Coverage Ratios")
    lev_headers = ["Ratio", "Current", "Pro Forma (+$5M)", "Threshold (Hum Core)"]
    lev_widths = [40, 28, 32, 38]
    lev_aligns = ["L", "R", "R", "R"]
    pf_debt = total_debt + 5e6
    lev_rows = [
        ["Debt / Revenue", f"{total_debt / r_l12m:.2f}x", f"{pf_debt / r_l12m:.2f}x", "0.75x"],
        ["Debt / EBITDA", f"{total_debt / e_l12m:.1f}x", f"{pf_debt / e_l12m:.1f}x", "4.0x"],
        ["Net Debt / EBITDA", f"{net_debt / e_l12m:.1f}x", f"{(net_debt + 5e6) / e_l12m:.1f}x", "3.0x"],
        ["EBITDA / Interest (DSCR)", f"{e_l12m / l12m_interest:.2f}x", "-", ">1.0x"],
    ]
    pdf.add_table(lev_headers, lev_rows, lev_widths, lev_aligns)

    pdf.body_text(
        f"EBITDA of {_fmt(e_l12m)} does not cover L12M interest expense of {_fmt(l12m_interest)}, "
        f"yielding a DSCR of {e_l12m / l12m_interest:.2f}x. Pro forma leverage of "
        f"{pf_debt / e_l12m:.1f}x Debt/EBITDA exceeds the Hum Core threshold (4.0x) by over 4x."
    )

    # ── Section 6: Credit Box Results ─────────────────────────────────

    pdf.section_heading(6, "Credit Box Scoring (April 13, 2026)")
    pdf.body_text(
        "All four Hum credit boxes scored this deal at 0.0. Below are the kill criteria "
        "that triggered failure in each box."
    )

    for cb in rec.get("credit_box_results", []):
        pdf.sub_heading(f"{cb['credit_box_name']} - Score: {cb['score']:.0f}")
        cb_headers = ["Feature", "Company", "Threshold", "Op", "Score", "Max"]
        cb_widths = [42, 24, 24, 12, 16, 16]
        cb_aligns = ["L", "R", "R", "C", "R", "R"]
        cb_rows = []
        for block in cb.get("detail_blocks", []):
            for c in block.get("criteria", []):
                score = c.get("score")
                best = c.get("best_possible_score")
                score_s = f"{score:.0f}" if score is not None else ""
                best_s = f"{best:.0f}" if best is not None else ""
                ov = c.get("opportunity_value", "")
                # Truncate long values
                if ov and len(ov) > 15:
                    try:
                        ov = f"{float(ov):,.2f}"
                    except ValueError:
                        ov = ov[:15]
                cv = c.get("credit_box_value", "")
                if cv and len(cv) > 15:
                    cv = cv[:15]
                cb_rows.append([
                    c["feature_name"][:30],
                    ov, cv,
                    c.get("operator", ""),
                    score_s, best_s,
                ])
        if cb_rows:
            pdf.add_table(cb_headers, cb_rows, cb_widths, cb_aligns)

    # ── Section 7: Risk Assessment ────────────────────────────────────

    pdf.section_heading(7, "Risk Assessment")
    risk_headers = ["Risk Factor", "Severity", "Detail"]
    risk_widths = [32, 20, 110]
    risk_aligns = ["L", "C", "L"]
    risk_rows = [
        ["Leverage", "CRITICAL", f"12.1x Debt/EBITDA; pro forma 16.6x. DSCR 0.77x."],
        ["Revenue Decline", "HIGH", "44% drop from 2023 peak; 2026 Q1 is lowest quarter."],
        ["Debt Stacking", "HIGH", "8+ lenders incl. MCA/rev-advance. Refinancing motive."],
        ["Litigation", "MEDIUM", "Active class action (C.D. Cal. 2:23-cv-01959)."],
        ["Regulatory", "MEDIUM", "2018 FDA warning letter to contract manufacturer."],
        ["Reputation", "MEDIUM", "BBB 'F' rating with unresolved complaints."],
        ["Concentration", "LOW", "Single industry (supplements) but diversified channels."],
    ]
    pdf.add_table(risk_headers, risk_rows, risk_widths, risk_aligns)

    # ── Section 8: Data Provenance ────────────────────────────────────

    pdf.section_heading(8, "Data Provenance")
    pdf.body_text(
        f"This analysis is based on a Hum Capital data snapshot containing:"
    )
    prov_headers = ["Data Source", "Count", "Detail"]
    prov_widths = [45, 20, 80]
    prov_rows = [
        ["Financial Periods", "49", "Mar 2022 - Mar 2026 (monthly)"],
        ["Labeled Accounts", str(len(rec.get("labeled_accounts", []))), "Machine-labeled from NetSuite"],
        ["Pipeline Files", str(len(rec.get("files", []))), "14 raw + 14 cleaned + 14 labeled"],
        ["Lineage Edges", str(len(rec.get("file_lineage", []))), "Full raw-to-metric provenance chain"],
        ["Memo Fields", str(len(rec["memo"]["fields"]) if rec.get("memo") else 0), "SFDC + LLM + FinanceLab sources"],
        ["Credit Box Results", str(len(rec.get("credit_box_results", []))), "4 strategies, scored Apr 13, 2026"],
    ]
    pdf.add_table(prov_headers, prov_rows, prov_widths)

    # ── Section 9: Recommendation ─────────────────────────────────────

    pdf.section_heading(9, "Recommendation")
    pdf.recommendation_box("RECOMMENDATION: DECLINE", is_decline=True)

    pdf.bold_text("Three independent quantitative signals converge:")
    pdf.ln(2)

    pdf.body_text(
        f"1. Unsustainable leverage. {_fmt(total_debt)} total debt on {_fmt(e_l12m)} EBITDA = "
        f"{total_debt / e_l12m:.0f}x levered. Adding $5M takes it to "
        f"{pf_debt / e_l12m:.0f}x. No private credit fund should be the 9th lender "
        f"in this stack at these ratios."
    )
    pdf.body_text(
        f"2. Negative debt service coverage. EBITDA does not cover interest "
        f"({e_l12m / l12m_interest:.2f}x DSCR). We would be lending into a structure "
        f"where the borrower is already cash-flow-negative after debt service."
    )
    pdf.body_text(
        f"3. Revenue decline + debt stacking. Revenue fell 44% from 2023 peak and "
        f"2026 Q1 ({_fmt(qs_26q1)}) is the worst quarter on record. Meanwhile total "
        f"debt grew from ~$3.7M (early 2022) to {_fmt(total_debt)}."
    )

    pdf.ln(4)
    pdf.bold_text("Conditions for reconsideration:")
    pdf.body_text(
        "(a) Subordination or payoff of at least $8M of existing debt; "
        "(b) A detailed Prinova term sheet confirming the $7M is on acceptable terms; "
        "(c) Evidence of sustained revenue growth in Q2 2026 above $6.5M quarterly run rate."
    )

    # ── Write ─────────────────────────────────────────────────────────

    pdf.output(str(output_path))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate an investment memo PDF from a CompanySnapshot Avro file.",
    )
    parser.add_argument("avro_file", help="Path to the .avro file.")
    parser.add_argument("-o", "--output",
                        help="Output PDF path. Defaults to same name with .pdf extension.")
    args = parser.parse_args()

    avro_path = Path(args.avro_file)
    if not avro_path.exists():
        print(f"Error: {avro_path} not found.", file=sys.stderr)
        sys.exit(1)

    out_path = Path(args.output) if args.output else avro_path.with_suffix(".pdf")
    generate_memo_pdf(avro_path, out_path)
    print(f"PDF written to {out_path}")
