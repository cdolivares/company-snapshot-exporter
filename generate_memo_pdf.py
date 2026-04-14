#!/usr/bin/env python3
"""Generate a professional investment committee memo PDF for Kaged Muscle LLC."""

from fpdf import FPDF
import os

OUTPUT_PATH = os.path.expanduser("~/Desktop/Kaged_Muscle_LLC_Investment_Memo_20260414.pdf")


class MemoPDF(FPDF):
    """Custom PDF with headers/footers for IC memos."""

    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="Letter")
        self.set_auto_page_break(auto=True, margin=20)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5, "CONFIDENTIAL - Investment Committee Memorandum - Kaged Muscle LLC", align="C")
        self.ln(8)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")

    # ── helpers ──

    def _color(self, hex_str):
        h = hex_str.lstrip("#")
        return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))

    def section_title(self, number, title):
        self.ln(4)
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(20, 40, 80)
        self.cell(0, 8, f"{number}. {title.upper()}", new_x="LMARGIN", new_y="NEXT")
        # underline
        self.set_draw_color(20, 40, 80)
        self.set_line_width(0.5)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def sub_title(self, label):
        self.set_font("Helvetica", "B", 10.5)
        self.set_text_color(40, 60, 100)
        self.cell(0, 6, label, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def body(self, text):
        self.set_font("Helvetica", "", 9.5)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 4.8, text)
        self.ln(2)

    def body_bold(self, text):
        self.set_font("Helvetica", "B", 9.5)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 4.8, text)
        self.ln(2)

    def bullet(self, text, indent=8):
        x = self.get_x()
        self.set_font("Helvetica", "", 9.5)
        self.set_text_color(30, 30, 30)
        self.set_x(x + indent)
        self.cell(4, 4.8, "-")
        self.multi_cell(0, 4.8, text)
        self.ln(0.5)

    def numbered_item(self, num, text, indent=8):
        x = self.get_x()
        self.set_font("Helvetica", "B", 9.5)
        self.set_text_color(30, 30, 30)
        self.set_x(x + indent)
        self.cell(6, 4.8, f"{num}.")
        self.set_font("Helvetica", "", 9.5)
        self.multi_cell(0, 4.8, text)
        self.ln(0.5)

    def table(self, headers, rows, col_widths=None, highlight_rows=None):
        """Render a table with alternating row shading."""
        highlight_rows = highlight_rows or set()
        avail = self.w - self.l_margin - self.r_margin
        if col_widths is None:
            col_widths = [avail / len(headers)] * len(headers)

        # header row
        self.set_font("Helvetica", "B", 8.5)
        self.set_fill_color(20, 40, 80)
        self.set_text_color(255, 255, 255)
        for i, h in enumerate(headers):
            self.cell(col_widths[i], 6, h, border=0, fill=True, align="C")
        self.ln()

        # data rows
        self.set_font("Helvetica", "", 8.5)
        for r_idx, row in enumerate(rows):
            if r_idx in highlight_rows:
                self.set_font("Helvetica", "B", 8.5)
                self.set_fill_color(255, 235, 235)
                self.set_text_color(160, 30, 30)
            elif r_idx % 2 == 0:
                self.set_fill_color(245, 247, 250)
                self.set_text_color(30, 30, 30)
                self.set_font("Helvetica", "", 8.5)
            else:
                self.set_fill_color(255, 255, 255)
                self.set_text_color(30, 30, 30)
                self.set_font("Helvetica", "", 8.5)

            for i, val in enumerate(row):
                align = "L" if i == 0 else "R"
                self.cell(col_widths[i], 5.5, str(val), border=0, fill=True, align=align)
            self.ln()

        self.ln(3)

    def kv_table(self, pairs, key_width=50):
        """Key-value table for deal summary boxes."""
        val_width = self.w - self.l_margin - self.r_margin - key_width
        for i, (k, v) in enumerate(pairs):
            if i % 2 == 0:
                self.set_fill_color(245, 247, 250)
            else:
                self.set_fill_color(255, 255, 255)
            self.set_font("Helvetica", "B", 9)
            self.set_text_color(50, 50, 50)
            self.cell(key_width, 6, k, fill=True)
            self.set_font("Helvetica", "", 9)
            self.set_text_color(30, 30, 30)
            self.cell(val_width, 6, v, fill=True)
            self.ln()
        self.ln(3)


def build():
    pdf = MemoPDF()
    pdf.alias_nb_pages()
    pdf.add_page()

    # ── Cover / Title Block ──
    pdf.ln(15)
    pdf.set_font("Helvetica", "B", 28)
    pdf.set_text_color(20, 40, 80)
    pdf.cell(0, 12, "INVESTMENT COMMITTEE", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 12, "MEMORANDUM", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Red verdict banner
    pdf.set_fill_color(180, 30, 30)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 14)
    bw = 90
    pdf.set_x((pdf.w - bw) / 2)
    pdf.cell(bw, 10, "RECOMMENDATION: DECLINE", fill=True, align="C")
    pdf.ln(10)

    pdf.set_font("Helvetica", "I", 10)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 5, "CONFIDENTIAL", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    # Deal summary KV
    pdf.kv_table([
        ("Date", "April 14, 2026"),
        ("Borrower", "Kaged Muscle LLC (d/b/a \"Kaged\")"),
        ("Sector", "Sports Nutrition / Dietary Supplements (NAICS 44-45)"),
        ("Headquarters", "Huntington Beach / Costa Mesa, California"),
        ("Deal Type", "Cash Flow Lending"),
        ("Requested Facility", "$5,000,000"),
        ("Use of Proceeds", "Inventory / Working Capital; Debt Refinancing"),
        ("Origination Fee", "$0"),
        ("Target Close Date", "March 16, 2026"),
        ("Current Status", "CLOSED LOST (March 16, 2026)"),
    ], key_width=48)

    # ── Executive Summary ──
    pdf.section_title("", "EXECUTIVE SUMMARY")
    pdf.body(
        "We do not recommend extending credit to Kaged Muscle LLC. The business exhibits a deteriorating "
        "revenue trajectory, dangerously high leverage, a fragmented and expensive existing debt stack that "
        "signals serial distress borrowing, and material legal/reputational overhang. The company's LTM "
        "interest burden alone ($1.44M) nearly consumes the entirety of its EBITDA ($1.16M), leaving "
        "essentially zero fixed charge coverage for a new facility. The deal was correctly declined by our "
        "credit box on March 16, 2026."
    )

    # ── 1. Company Overview ──
    pdf.add_page()
    pdf.section_title("1", "COMPANY OVERVIEW")
    pdf.body(
        "Kaged is an \"ultra-premium\" sports nutrition brand founded in 2014 by Michael McClane "
        "(Co-Founder, President & CEO). The product line spans pre-workouts, protein powders, creatine, "
        "hydration, greens, and multivitamins. Distribution channels include kaged.com (DTC), Amazon, "
        "Vitamin Shoppe, GNC.com, Costco Next, and Bodybuilding.com. The company emphasizes third-party "
        "testing, transparent labeling, and banned-substance-free formulations."
    )
    pdf.sub_title("Management")
    pdf.body(
        "McClane is a CPA (PA, 2001) with a BS in Business Economics from UC Santa Barbara (1991). "
        "Prior to Kaged, he served as COO/CFO of Bodybuilding.com (2009-2013) and held CFO roles at "
        "US Auto Parts, Storecast Merchandising, and FASTNET Corporation, after starting at Arthur "
        "Andersen. He is the sole visible C-suite operator, which presents key-man risk. Chief Innovation "
        "Officer Brian Rand is the only other named senior leader. The company's controller, Scott "
        "Fjelstad, was the primary deal contact."
    )
    pdf.sub_title("Competitive Landscape")
    pdf.body(
        "Kaged competes against Transparent Labs, Legion Athletics, Naked Nutrition, Promix Nutrition, "
        "and RAW Nutrition -- all private, DTC-oriented, clean-label supplement brands. None publicly "
        "disclose financials. The segment is crowded, low-barrier, and marketing-intensive."
    )

    # ── 2. Financial Analysis ──
    pdf.section_title("2", "FINANCIAL ANALYSIS")
    pdf.sub_title("2a. Income Statement Summary")

    cw = [50, 38, 38, 38, 28]
    pdf.table(
        ["Metric", "CY2024", "CY2025", "LTM (Apr25-Mar26)", "Trend"],
        [
            ["Net Revenue",       "$24,861,160", "$25,395,793", "$24,661,972", "Flat"],
            ["COGS",              "$11,538,244", "$11,820,198", "$11,348,915", ""],
            ["Gross Profit",      "$13,322,917", "$13,575,595", "$13,313,057", ""],
            ["Gross Margin",      "53.6%",       "53.5%",       "54.0%",       "Stable"],
            ["Sales & Marketing", "$4,507,823",  "$4,459,572",  "$4,325,376",  ""],
            ["OpEx (excl. S&M)",  "$9,647,184",  "$8,237,149",  "$7,857,239",  "Cuts"],
            ["Total OpEx",        "$14,155,007", "$12,696,721", "$12,182,616", ""],
            ["D&A",               "$36,954",     "$36,954",     "$33,874",     ""],
            ["EBITDA",            "($795,137)",  "$915,828",    "$1,164,315",  "Improving"],
            ["EBITDA Margin",     "-3.2%",       "3.6%",        "4.7%",        ""],
            ["Interest Expense",  "$1,450,354",  "$1,391,412",  "$1,443,925",  "Sticky"],
            ["Net Income",        "Negative",    "Negative",    "($359,101)",  "Loss"],
        ],
        col_widths=cw,
        highlight_rows={8, 10, 11},
    )

    pdf.body(
        "Key observations: Revenue is flat-to-declining -- CY2024 to LTM revenue contracted by ~$200K. "
        "The self-reported annualized revenue of $25.16M is aspirational relative to the LTM actual of "
        "$24.66M. EBITDA turned positive only in CY2025, driven entirely by ~$1.4M in OpEx cuts, not "
        "revenue growth. The self-reported EBITDA of $868K roughly aligns but is razor-thin. Interest "
        "expense ($1.44M LTM) exceeds EBITDA ($1.16M LTM), resulting in a fixed charge coverage ratio "
        "of approximately 0.81x -- the company cannot service its existing debt from operating cash flow."
    )

    pdf.sub_title("2b. Monthly Revenue Trajectory (Structural Decline)")
    cw2 = [24, 30, 6, 24, 30]
    pdf.table(
        ["Period", "Revenue", "", "Period", "Revenue"],
        [
            ["May 2023", "$4,097,460", "", "Jan 2025", "$2,434,885"],
            ["Aug 2023", "$5,544,710", "", "Apr 2025", "$2,404,237"],
            ["Dec 2023", "$3,469,230", "", "Jul 2025", "$2,203,203"],
            ["Jan 2024", "$2,356,260", "", "Oct 2025", "$1,988,675"],
            ["Apr 2024", "$2,127,878", "", "Dec 2025", "$1,815,334"],
            ["Jul 2024", "$1,907,151", "", "Jan 2026", "$2,200,562"],
            ["Oct 2024", "$2,134,237", "", "Mar 2026", "$1,507,909"],
        ],
        col_widths=cw2,
        highlight_rows={6},
    )
    pdf.body(
        "Revenue has fallen 63% from the August 2023 peak ($5.54M) to March 2026 ($1.51M). The March "
        "2026 figure is the lowest monthly revenue in the entire dataset. This is not seasonality -- it "
        "is a structural decline spanning 2.5 years."
    )

    # ── 2c. Balance Sheet ──
    pdf.add_page()
    pdf.sub_title("2c. Balance Sheet (as of March 2026)")
    cw3 = [80, 40]
    pdf.table(
        ["Category", "Amount"],
        [
            ["ASSETS", ""],
            ["Cash & Cash Equivalents",      "$682,128"],
            ["Inventory (net)",              "$2,462,556"],
            ["Accounts Receivable (net)",    "$445,864"],
            ["Prepaid Expenses",             "$1,671,611"],
            ["Other Current Assets",         "($31,683)"],
            ["Total Current Assets",         "~$5,230,476"],
            ["PP&E (net)",                   "$34,368"],
            ["Intangibles (net)",            "$136,338"],
            ["Other Non-Current Assets",     "$137,250"],
            ["", ""],
            ["LIABILITIES", ""],
            ["Current Debt",                 "$6,052,164"],
            ["Accounts Payable",             "$1,725,846"],
            ["Accrued Liabilities",          "$1,623,394"],
            ["Other Current Liabilities",    "$2,045,100"],
            ["Total Current Liabilities",    "~$11,751,487"],
            ["Long-Term Debt",               "$8,951,530"],
            ["", ""],
            ["EQUITY", ""],
            ["Paid-In Capital",              "$2,005,000"],
            ["Retained Earnings",            "($2,954,404)"],
        ],
        col_widths=cw3,
        highlight_rows={12, 16, 17},
    )

    # ── 3. Leverage & Debt Structure ──
    pdf.section_title("3", "LEVERAGE & DEBT STRUCTURE -- THE CRITICAL RISK")
    pdf.sub_title("3a. Total Debt Summary")
    cw4 = [80, 40]
    pdf.table(
        ["Debt Category", "Amount"],
        [
            ["Current Debt (short-term)",       "$6,052,164"],
            ["Long-Term Debt",                  "$8,951,530"],
            ["Assembled Brands (other liab.)",  "$1,074,594"],
            ["Slope (other liab.)",             "$222,285"],
            ["Due to MJM (other liab.)",        "$720,000"],
            ["Total Debt & Debt-Like Obligations", "~$17,020,573"],
        ],
        col_widths=cw4,
        highlight_rows={5},
    )

    pdf.sub_title("3b. Key Credit Metrics")
    cw5 = [55, 25, 40]
    pdf.table(
        ["Metric", "Value", "Assessment"],
        [
            ["Total Debt / LTM Revenue",  "0.69x",   "Elevated for CPG"],
            ["Total Debt / LTM EBITDA",   "14.6x",   "Extremely distressed"],
            ["Interest / EBITDA (FCCR)",   "0.81x",   "Cannot cover interest"],
            ["Current Ratio",              "0.45x",   "Deeply insolvent (current)"],
            ["Cash on Hand",               "$682K",   "~10 days of revenue"],
            ["Net Working Capital",        "($6.5M)", "Severely negative"],
        ],
        col_widths=cw5,
        highlight_rows={1, 2, 3, 4, 5},
    )

    pdf.sub_title("3c. The Debt Stack is a Red Flag in Itself")
    pdf.body(
        "The company has 25+ distinct debt instruments across a patchwork of non-bank, fintech, and "
        "MCA-style lenders:"
    )
    pdf.bullet("Prinova (supplier financing): $7.0M -- the largest single obligation, likely tied to raw materials")
    pdf.bullet("Kickfurther (inventory co-ops): $1.04M across 3 co-ops -- crowdfunded inventory financing")
    pdf.bullet("Clearco (revenue-based financing): $365K across 10+ tranches -- classic MCA-style")
    pdf.bullet("Shopify Capital: $744K across 3 facilities")
    pdf.bullet("Webfunder (MCA): $1.03M across 3 facilities")
    pdf.bullet("NewCo Capital Group: $697K")
    pdf.bullet("Assembled Brands: $1.07M")
    pdf.bullet("Insider loans (MJM / \"Alex\"): $2.44M combined")
    pdf.bullet("SBA EIDL (COVID-era): $140K")
    pdf.bullet("Accrued Interest: $1.48M -- the company is NOT current on interest payments")
    pdf.ln(2)
    pdf.body(
        "This debt stack tells a story: the company has been serially borrowing from increasingly "
        "expensive, short-duration capital providers to plug cash flow gaps. The $1.48M of accrued "
        "(unpaid) interest confirms they are struggling to service even these obligations. Adding another "
        "$5M facility on top of this structure would be layering risk on top of distress."
    )

    # ── 4. Background Check & Legal ──
    pdf.add_page()
    pdf.section_title("4", "BACKGROUND CHECK & LEGAL RISKS")
    pdf.numbered_item(1,
        "BBB \"F\" Rating: Multiple unresolved customer complaints on fulfillment and refunds. Signals "
        "operational/customer service strain that drives chargebacks and churn."
    )
    pdf.ln(1)
    pdf.numbered_item(2,
        "Consumer Class Action (Gonzales v. Kaged Muscle, Case No. 2:23-cv-01959, C.D. Cal., filed "
        "March 2023): Alleges mislabeling and consumer protection violations. Outcome unclear, but "
        "represents meaningful legal and reputational overhang for a brand built on \"transparency.\""
    )
    pdf.ln(1)
    pdf.numbered_item(3,
        "FDA Warning Letter (2018, MARCS-CMS 541391): Addressed to contract manufacturer Vireo "
        "Resources for GMP and misbranding violations on \"Kaged Muscle Patented C-HCl\" products. "
        "While directed at the manufacturer, it exposes supply chain quality risk."
    )

    # ── 5. Credit Box Results ──
    pdf.section_title("5", "CREDIT BOX RESULTS")
    cw6 = [50, 24, 60]
    pdf.table(
        ["Credit Box", "Outcome", "Notes"],
        [
            ["Hum Core",              "Passed*", "Passed deal size, product type, sponsorship; rejected at final HF stage"],
            ["Hum Asset (ABL)",       "FAILED",  "ABL Leverage = 7.98x vs. 1.0x threshold"],
            ["Hum Growth - High GM",  "FAILED",  "Capital product mismatch (Cash Flow vs. Growth Debt)"],
            ["Hum Growth - Low GM",   "FAILED",  "Capital product mismatch"],
        ],
        col_widths=cw6,
        highlight_rows={1, 2, 3},
    )
    pdf.body(
        "The deal initially passed the Talcott and HF Core credit boxes in late February but was "
        "ultimately declined by the HF Credit Box on March 16, 2026 with reason: \"Did not pass "
        "HF Credit Box.\""
    )

    # ── 6. Deal Intelligence & Timeline ──
    pdf.section_title("6", "DEAL INTELLIGENCE & TIMELINE")
    cw7 = [30, 104]
    pdf.table(
        ["Date", "Event"],
        [
            ["Aug 2025",     "Inbound via Oval Ventures (referral). Aravind routes internally. $3-4M refinance."],
            ["Feb 23, 2026", "MNDA signed. Kaged re-engages after ~6 month gap."],
            ["Feb 24, 2026", "Passes Talcott Credit Box. Chartbook prepared by Colin's team."],
            ["Feb 27, 2026", "Passes HF Core Credit Box (Core Score: 1). Moves to Preparing for Distribution."],
            ["Mar 16, 2026", "DECLINED -- \"Did not pass HF Credit Box.\" Deal marked Closed Lost."],
        ],
        col_widths=cw7,
        highlight_rows={4},
    )
    pdf.body(
        "The 6-month gap between initial submission and re-engagement (Aug 2025 to Feb 2026) suggests "
        "the company shopped other options first and returned when those didn't materialize. The deal "
        "originated via Oval Ventures. No call transcripts were found in the database."
    )

    # ── 7. Summary of Concerns ──
    pdf.section_title("7", "SUMMARY OF CONCERNS")
    pdf.numbered_item(1,
        "Structural revenue decline: Revenue has fallen ~63% from peak and hit a dataset low in "
        "March 2026. This is not a \"soft quarter\" -- it's a 2.5-year downtrend."
    )
    pdf.numbered_item(2,
        "Leverage is extreme: 14.6x Debt/EBITDA with a current ratio of 0.45x. The company is "
        "technically insolvent on a current basis."
    )
    pdf.numbered_item(3,
        "Cannot service existing debt: FCCR of 0.81x. $1.48M of accrued unpaid interest. Adding "
        "$5M more debt is unjustifiable."
    )
    pdf.numbered_item(4,
        "Distress borrowing pattern: 25+ lender relationships across MCAs, revenue-based financing, "
        "crowdfunded inventory, insider loans -- classic signs of a company spiraling through "
        "progressively more expensive capital."
    )
    pdf.numbered_item(5,
        "Legal and reputational overhang: Active class action, BBB \"F\" rating, and historical "
        "FDA supply chain issues."
    )
    pdf.numbered_item(6, "Key-man risk: One visible C-suite executive (Michael McClane).")
    pdf.numbered_item(7,
        "Thin equity cushion: $2.0M paid-in capital vs. ~$17M total debt. Equity is ~10% of the "
        "capital structure."
    )

    # ── 8. Next Steps ──
    pdf.section_title("8", "NEXT STEPS")
    pdf.body_bold("Given our DECLINE recommendation, the following are the only actionable items:")
    pdf.ln(1)
    pdf.numbered_item(1,
        "No re-engagement at this time. The March 16 credit box decline was correct. The quantitative "
        "picture has only worsened (March 2026 revenue was $1.51M, the lowest on record)."
    )
    pdf.numbered_item(2,
        "Monitor passively via Oval Ventures. If the referral partner reports a material change "
        "(e.g., major retail distribution win, equity infusion, or meaningful revenue inflection), "
        "we could revisit. Threshold for re-evaluation: (a) LTM revenue stabilized above $28M, "
        "(b) EBITDA margin above 8%, and (c) total debt reduced below $10M."
    )
    pdf.numbered_item(3,
        "Flag for the MCA refinance pipeline. If Kaged takes on additional MCA debt (likely given "
        "their borrowing pattern), they may return in 6-12 months in worse shape but with a more "
        "urgent refinance need. At that point, the calculus changes only if there is a credible path "
        "to deleveraging and an asset base (inventory, AR) we can collateralize at a steep discount."
    )
    pdf.numbered_item(4,
        "Do not waive origination fee in any future engagement. The $0 fee proposed here underpriced "
        "the credit work required for a borrower of this risk profile."
    )

    # ── Footer note ──
    pdf.ln(8)
    pdf.set_draw_color(180, 180, 180)
    pdf.set_line_width(0.3)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(0, 3.8,
        "This memorandum is based on data as of the April 14, 2026 snapshot. Financial data sourced "
        "from the company's NetSuite general ledger (P&L and balance sheet) connected via Hum's data "
        "integration platform. Deal metadata from Salesforce CRM. Background check, management, and "
        "competitive data from automated field refresh and LLM-generated research."
    )

    pdf.output(OUTPUT_PATH)
    print(f"PDF saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    build()
