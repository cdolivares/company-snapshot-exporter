#!/usr/bin/env python3
"""Convert investment memo .txt files to branded Hum Capital PDFs.

Follows the reference IC memo layout: clean white pages, dark navy tables,
centered title page, with Hum's 2026 design-system accents.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from fpdf import FPDF

# ── Hum 2026 Design System Palette (used sparingly) ─────────────────────
NAVY       = (15, 23, 42)       # #0F172A  slate-900  — headers, table bars
BRAND      = (1, 18, 194)       # #0112C2  brand-700  — accent line
BRAND_LT   = (40, 65, 237)      # #2841ED  brand-500  — accent
SLATE_200  = (226, 232, 240)    # #E2E8F0  — light border
SLATE_100  = (241, 245, 249)    # #F1F5F9  — zebra stripe
SLATE_50   = (248, 250, 252)    # #F8FAFC
WHITE      = (255, 255, 255)
BLACK      = (30, 30, 30)       # near-black body text
GRAY_SUB   = (100, 116, 139)    # #64748B  slate-500  — subtle / header text
GRAY_LT    = (148, 163, 184)    # #94A3B8  slate-400  — very subtle
RED        = (220, 38, 38)      # #DC2626  — decline / breach
RED_BG     = (185, 28, 28)      # #B91C1C  — recommendation banner
GREEN_TXT  = (5, 150, 105)      # #059669  — pass / improving

# ── Fonts ────────────────────────────────────────────────────────────────
FONT_DIR = (
    Path(__file__).resolve().parent.parent
    / "capital" / "projects" / "frontend-v2"
    / "src" / "root" / "styles" / "fonts"
)
SUPERA_EB = str(FONT_DIR / "Supera_Gothic" / "SuperaGothic-ExtraBold.otf")

SYS = Path("/System/Library/Fonts/Supplemental")
ARIAL      = str(SYS / "Arial.ttf")
ARIAL_B    = str(SYS / "Arial Bold.ttf")
ARIAL_I    = str(SYS / "Arial Italic.ttf")
ARIAL_BI   = str(SYS / "Arial Bold Italic.ttf")

PAGE_W   = 210
MARGIN   = 25
CONTENT  = PAGE_W - 2 * MARGIN


# ═══════════════════════════════════════════════════════════════════════════
#  PDF class
# ═══════════════════════════════════════════════════════════════════════════

class MemoPDF(FPDF):

    def __init__(self, company: str):
        super().__init__("P", "mm", "A4")
        self.company = company
        self.total_pages = 0
        self.set_margins(MARGIN, 15, MARGIN)
        self.set_auto_page_break(True, margin=22)
        self._load_fonts()

    def _load_fonts(self):
        self.add_font("Title", "", SUPERA_EB)
        self.add_font("F", "",  ARIAL)
        self.add_font("F", "B", ARIAL_B)
        self.add_font("F", "I", ARIAL_I)
        self.add_font("F", "BI", ARIAL_BI)

    # ── header on pages 2+ ──────────────────────────────────────────────
    def header(self):
        if self.page_no() <= 1:
            return
        self.set_y(8)
        self.set_font("F", "I", 7.5)
        self.set_text_color(*GRAY_SUB)
        self.cell(
            CONTENT, 4,
            f"CONFIDENTIAL  -  Investment Committee Memorandum  -  {self.company}",
            align="C", new_x="LMARGIN", new_y="NEXT",
        )
        self.set_draw_color(*SLATE_200)
        y = self.get_y() + 1
        self.line(MARGIN, y, PAGE_W - MARGIN, y)
        self.set_y(y + 4)

    # ── footer ──────────────────────────────────────────────────────────
    def footer(self):
        self.set_y(-16)
        self.set_font("F", "", 8)
        self.set_text_color(*GRAY_LT)
        self.cell(
            CONTENT, 5,
            f"Page {self.page_no()}/{{nb}}",
            align="C",
        )


# ═══════════════════════════════════════════════════════════════════════════
#  Parsing helpers
# ═══════════════════════════════════════════════════════════════════════════

def _extract_fields(text: str) -> dict[str, str]:
    """Pull header metadata from box-drawing tables or 'Key: Value' lines."""
    fields: dict[str, str] = {}
    for m in re.finditer(r"\u2502\s*(.+?)\s*\u2502\s*(.+?)\s*\u2502", text[:3000]):
        k, v = m.group(1).strip(), m.group(2).strip()
        if k and v and k != v:
            fields[k] = v
    for m in re.finditer(
        r"^\s*(Date|Prepared [Bb]y|Company|Borrower|Sector|HQ|Headquarters|"
        r"Deal Type|Existing Exposure|Requested Facility|Use of Proceeds|"
        r"Origination Fee|Current Status|IC Question|Target Close Date):\s*(.+)$",
        text[:3000], re.MULTILINE,
    ):
        fields[m.group(1)] = m.group(2).strip()
    return fields


def _extract_recommendation(text: str) -> str:
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("RECOMMENDATION:"):
            return s
    return ""


def _parse_table_block(lines: list[str]) -> list[list[str]]:
    """Parse lines with │ delimiters into rows of cell strings."""
    rows: list[list[str]] = []
    for ln in lines:
        s = ln.strip()
        if not s or re.match(r"^[\u250c\u252c\u2510\u251c\u253c\u2524\u2514\u2534\u2518\u2500]+$", s):
            continue
        if "\u2502" in s:
            cells = [c.strip() for c in s.split("\u2502")]
            cells = [c for c in cells if c]
            if cells:
                rows.append(cells)
    return rows


def _is_negative_highlight(cell: str) -> bool:
    """Should this cell be rendered in red?"""
    t = cell.strip().upper()
    return bool(re.search(
        r"BREACH|FAIL|NEGATIVE|DECLINE|CLOSED LOST|LOSS|"
        r"DISTRESS|INSOLVENT|CANNOT|STICKY|SEVERELY|EXTREMELY|"
        r"RED FLAG",
        t,
    )) or (t.startswith("(") and t.endswith(")") and "$" in t)  # ($xxx)


def _is_positive_highlight(cell: str) -> bool:
    t = cell.strip().upper()
    return bool(re.search(r"\bPASS\b|\bIMPROVING\b|\bSTABLE\b|\bWON\b", t))


def _is_category_row(cells: list[str]) -> bool:
    """Detect bold category rows like 'ASSETS' or 'LIABILITIES'."""
    if len(cells) == 2 and not cells[1].strip():
        return True
    if len(cells) >= 1:
        t = cells[0].strip().upper()
        if t in ("ASSETS", "LIABILITIES", "EQUITY", ""):
            return True
    return False


# ═══════════════════════════════════════════════════════════════════════════
#  Rendering
# ═══════════════════════════════════════════════════════════════════════════

def _render_title_page(pdf: MemoPDF, fields: dict, recommendation: str, date: str):
    """Page 1: centered title, recommendation banner, key-facts table, exec summary stub."""
    pdf.add_page()
    pdf.ln(18)

    # Title
    pdf.set_font("Title", size=22)
    pdf.set_text_color(*NAVY)
    pdf.cell(CONTENT, 11, "INVESTMENT COMMITTEE", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(CONTENT, 11, "MEMORANDUM", align="C", new_x="LMARGIN", new_y="NEXT")

    # Thin brand accent line under title
    pdf.ln(3)
    lw = 50
    pdf.set_draw_color(*BRAND)
    pdf.set_line_width(0.6)
    pdf.line(PAGE_W / 2 - lw / 2, pdf.get_y(), PAGE_W / 2 + lw / 2, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.ln(5)

    # Recommendation banner
    if recommendation:
        is_neg = any(w in recommendation.upper() for w in ["DO NOT", "DECLINE", "NOT INVEST", "NOT EXTEND"])
        bg = RED_BG if is_neg else (5, 120, 85)
        short = recommendation.replace("RECOMMENDATION:", "").strip()
        full_label = f"RECOMMENDATION: {short}"
        pdf.set_fill_color(*bg)
        pdf.set_font("F", "B", 10)
        text_w = pdf.get_string_width(full_label) + 12
        if text_w <= CONTENT:
            # Single-line centered banner
            bw = min(text_w, CONTENT)
            pdf.set_x(PAGE_W / 2 - bw / 2)
            pdf.set_text_color(*WHITE)
            pdf.cell(bw, 9, full_label, fill=True, align="C",
                     new_x="LMARGIN", new_y="NEXT")
        else:
            # Multi-line: full-width banner with wrapped text
            pdf.set_x(MARGIN)
            pdf.set_text_color(*WHITE)
            pdf.multi_cell(CONTENT, 7, full_label, fill=True, align="C",
                           new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        pdf.set_font("F", "", 8)
        pdf.set_text_color(*GRAY_SUB)
        pdf.cell(CONTENT, 4, "CONFIDENTIAL", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # Key-facts table
    display_keys = [
        "Date", "Prepared By", "Prepared by", "Borrower", "Company",
        "Sector", "Headquarters", "HQ", "Deal Type",
        "Existing Exposure", "Requested Facility", "Use of Proceeds",
        "Origination Fee", "Target Close Date", "Current Status", "IC Question",
    ]
    shown: list[tuple[str, str]] = []
    seen_labels: set[str] = set()
    for k in display_keys:
        if k in fields and k.lower() not in seen_labels:
            shown.append((k, fields[k]))
            seen_labels.add(k.lower())

    if shown:
        col_l = 40
        col_r = CONTENT - col_l
        pdf.set_draw_color(*SLATE_200)
        y_top = pdf.get_y()
        pdf.line(MARGIN, y_top, MARGIN + CONTENT, y_top)
        for i, (label, value) in enumerate(shown):
            bg = SLATE_100 if i % 2 == 0 else WHITE
            pdf.set_fill_color(*bg)
            pdf.set_x(MARGIN)
            pdf.set_font("F", "B", 8.5)
            pdf.set_text_color(*NAVY)
            pdf.cell(col_l, 6, label, fill=True)
            pdf.set_font("F", "", 8.5)
            pdf.set_text_color(*BLACK)
            pdf.cell(col_r, 6, value[:100], fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.line(MARGIN, pdf.get_y(), MARGIN + CONTENT, pdf.get_y())
    pdf.ln(4)


def _render_section(pdf: MemoPDF, number: str, title: str):
    """Major section header: '1. TITLE' in bold navy with underline."""
    if pdf.get_y() > 250:
        pdf.add_page()
    pdf.ln(5)
    pdf.set_x(MARGIN)
    pdf.set_font("F", "B", 13)
    pdf.set_text_color(*NAVY)
    label = f"{number}. {title}" if number else title
    pdf.cell(CONTENT, 7, label, new_x="LMARGIN", new_y="NEXT")
    # underline
    pdf.set_draw_color(*NAVY)
    pdf.set_line_width(0.5)
    pdf.line(MARGIN, pdf.get_y() + 0.5, MARGIN + CONTENT, pdf.get_y() + 0.5)
    pdf.set_line_width(0.2)
    pdf.ln(4)


def _render_subsection(pdf: MemoPDF, label: str, title: str):
    if pdf.get_y() > 260:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_x(MARGIN)
    pdf.set_font("F", "B", 10)
    pdf.set_text_color(*NAVY)
    pdf.cell(CONTENT, 6, f"{label}. {title}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1.5)


def _render_table(pdf: MemoPDF, rows: list[list[str]]):
    """Render a data table: navy header, zebra rows, red/green highlights."""
    if not rows:
        return
    n_cols = max(len(r) for r in rows)
    if n_cols == 0:
        return

    # Column widths proportional to max content length
    col_max = [0] * n_cols
    for r in rows:
        for j, c in enumerate(r):
            if j < n_cols:
                col_max[j] = max(col_max[j], len(c))
    total = sum(col_max) or 1
    widths = [max(c / total * CONTENT, 14) for c in col_max]
    s = sum(widths)
    widths = [w * CONTENT / s for w in widths]

    ROW_H = 6.2

    # Check space
    needed = (len(rows) + 1) * ROW_H + 6
    if pdf.get_y() + needed > 275:
        pdf.add_page()

    pdf.ln(2)

    for ri, row in enumerate(rows):
        is_hdr = ri == 0

        if pdf.get_y() + ROW_H > 278:
            pdf.add_page()

        pdf.set_x(MARGIN)

        # Background
        if is_hdr:
            pdf.set_fill_color(*NAVY)
        elif ri % 2 == 0:
            pdf.set_fill_color(*SLATE_100)
        else:
            pdf.set_fill_color(*WHITE)

        is_cat = not is_hdr and _is_category_row(row)

        for j in range(n_cols):
            cell = row[j] if j < len(row) else ""
            w = widths[j]

            if is_hdr:
                pdf.set_font("F", "B", 7.5)
                pdf.set_text_color(*WHITE)
            elif is_cat:
                pdf.set_font("F", "B", 7.5)
                pdf.set_text_color(*NAVY)
            elif _is_negative_highlight(cell):
                pdf.set_font("F", "B", 7.5)
                pdf.set_text_color(*RED)
            elif _is_positive_highlight(cell):
                pdf.set_font("F", "", 7.5)
                pdf.set_text_color(*GREEN_TXT)
            else:
                pdf.set_font("F", "", 7.5)
                pdf.set_text_color(*BLACK)

            pdf.cell(w, ROW_H, cell[:65], fill=True)

        pdf.ln(ROW_H)

    # Bottom border
    pdf.set_draw_color(*SLATE_200)
    pdf.line(MARGIN, pdf.get_y(), MARGIN + CONTENT, pdf.get_y())
    pdf.ln(3)


def _render_paragraph(pdf: MemoPDF, text: str):
    pdf.set_x(MARGIN)
    pdf.set_font("F", "", 9)
    pdf.set_text_color(*BLACK)
    pdf.multi_cell(CONTENT, 4.5, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1.5)


def _render_italic_label(pdf: MemoPDF, text: str):
    """Render an italic sub-label like 'Management' or 'Key observations'."""
    pdf.set_x(MARGIN)
    pdf.set_font("F", "I", 9)
    pdf.set_text_color(*NAVY)
    pdf.cell(CONTENT, 5, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)


def _render_bullet(pdf: MemoPDF, text: str, numbered: str | None = None):
    indent = 5
    pdf.set_x(MARGIN + indent)
    pdf.set_font("F", "B", 9)
    pdf.set_text_color(*BLACK)
    prefix = f"{numbered}." if numbered else "-"
    pw = pdf.get_string_width(prefix + " ") + 1
    pdf.cell(pw, 4.5, prefix)
    pdf.set_font("F", "", 9)
    pdf.multi_cell(CONTENT - indent - pw, 4.5, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)


# ═══════════════════════════════════════════════════════════════════════════
#  Main document builder
# ═══════════════════════════════════════════════════════════════════════════

def build_pdf(memo_text: str, output_path: Path):
    fields = _extract_fields(memo_text)
    company = fields.get("Company") or fields.get("Borrower") or "Company"
    date = fields.get("Date", "April 2026")
    rec = _extract_recommendation(memo_text)

    pdf = MemoPDF(company)
    pdf.alias_nb_pages()

    # ── Title page ──────────────────────────────────────────────────────
    _render_title_page(pdf, fields, rec, date)

    # ── Parse body ──────────────────────────────────────────────────────
    lines = memo_text.splitlines()

    # Find where body starts (after recommendation line or second ---)
    body_start = 0
    dash_count = 0
    for i, ln in enumerate(lines):
        if ln.strip() == "---":
            dash_count += 1
        if ln.strip().startswith("RECOMMENDATION:"):
            # Skip the next --- after recommendation
            for j in range(i + 1, len(lines)):
                if lines[j].strip() == "---":
                    body_start = j + 1
                    break
            break
    if body_start == 0:
        body_start = min(30, len(lines))

    # Scan and render
    i = body_start
    table_buf: list[str] = []
    exec_summary_rendered = False

    while i < len(lines):
        ln = lines[i]
        stripped = ln.strip()

        # Skip separators
        if stripped == "---":
            if table_buf:
                _render_table(pdf, _parse_table_block(table_buf))
                table_buf = []
            i += 1
            continue

        # Skip duplicate recommendation
        if stripped.startswith("RECOMMENDATION:"):
            i += 1
            continue

        # ── Section headers ─────────────────────────────────────────────
        # Only treat as a section header if the title is short and mostly
        # uppercase (e.g. "1. COMPANY OVERVIEW"), not a long sentence that
        # happens to start with a number (e.g. "1. BBB 'F' Rating: ...").
        sec = re.match(r"^(I{1,3}V?|V?I{0,3}|[0-9]+)\.\s+(.+)$", stripped)
        if sec:
            title_text = sec.group(2)
            upper_ratio = sum(1 for c in title_text if c.isupper()) / max(len(title_text.replace(" ", "")), 1)
            if upper_ratio < 0.55 or len(title_text) > 70:
                sec = None  # not a section header — treat as numbered bullet

        subsec = re.match(r"^([0-9]+[a-z]|[A-Z])\.\s+(.+)$", stripped)
        if subsec:
            title_text = subsec.group(2)
            upper_ratio = sum(1 for c in title_text if c.isupper()) / max(len(title_text.replace(" ", "")), 1)
            if upper_ratio < 0.40 or len(title_text) > 80:
                subsec = None

        # Executive summary special case (first section, same page as title)
        if sec and not exec_summary_rendered and "EXECUTIVE SUMMARY" in stripped.upper():
            if table_buf:
                _render_table(pdf, _parse_table_block(table_buf))
                table_buf = []
            # Render on the same page (no new page)
            pdf.ln(2)
            pdf.set_x(MARGIN)
            pdf.set_font("F", "B", 13)
            pdf.set_text_color(*NAVY)
            lab = f"{sec.group(1)}.  {sec.group(2)}" if sec else stripped
            # Small dot prefix
            pdf.cell(CONTENT, 7, lab, new_x="LMARGIN", new_y="NEXT")
            pdf.set_draw_color(*NAVY)
            pdf.set_line_width(0.5)
            pdf.line(MARGIN, pdf.get_y() + 0.5, MARGIN + CONTENT, pdf.get_y() + 0.5)
            pdf.set_line_width(0.2)
            pdf.ln(4)
            exec_summary_rendered = True
            i += 1
            continue

        if sec and len(stripped) > 5:
            if table_buf:
                _render_table(pdf, _parse_table_block(table_buf))
                table_buf = []
            _render_section(pdf, sec.group(1), sec.group(2))
            i += 1
            continue

        if subsec and len(stripped) > 5:
            if table_buf:
                _render_table(pdf, _parse_table_block(table_buf))
                table_buf = []
            _render_subsection(pdf, subsec.group(1), subsec.group(2))
            i += 1
            continue

        # ── Table lines ─────────────────────────────────────────────────
        if "\u2502" in stripped or re.match(r"^[\u250c\u251c\u2514]", stripped):
            table_buf.append(stripped)
            i += 1
            continue
        if re.match(r"^[\u2510\u2524\u2518]", stripped):
            table_buf.append(stripped)
            i += 1
            continue

        # Flush pending table
        if table_buf:
            _render_table(pdf, _parse_table_block(table_buf))
            table_buf = []

        # ── Italic labels (e.g. "Management:", "Key observations:") ─────
        if stripped.endswith(":") and len(stripped) < 40 and not stripped[0].isdigit():
            _render_italic_label(pdf, stripped)
            i += 1
            continue
        if stripped.lower().startswith("key observations"):
            _render_italic_label(pdf, stripped)
            i += 1
            continue

        # ── Bullets ─────────────────────────────────────────────────────
        bm = re.match(r"^\s*[-\u2022]\s+(.+)$", stripped)
        nm = re.match(r"^\s*(\d+)\.\s+(.+)$", stripped)

        if bm:
            _render_bullet(pdf, bm.group(1))
            i += 1
            continue

        if nm and len(stripped) > 40:
            _render_bullet(pdf, nm.group(2), numbered=nm.group(1))
            i += 1
            continue

        # ── Regular paragraph ───────────────────────────────────────────
        # Skip the disclaimer line — it's rendered separately at the end
        if stripped and not stripped.startswith("This memorandum is based on"):
            _render_paragraph(pdf, stripped)
        i += 1

    # Flush
    if table_buf:
        _render_table(pdf, _parse_table_block(table_buf))

    # ── Disclaimer ──────────────────────────────────────────────────────
    disclaimer_parts: list[str] = []
    collecting = False
    for ln in lines:
        if ln.strip().startswith("This memorandum"):
            collecting = True
        if collecting and ln.strip():
            disclaimer_parts.append(ln.strip())
    disclaimer = " ".join(disclaimer_parts)
    if disclaimer:
        pdf.ln(8)
        pdf.set_draw_color(*SLATE_200)
        pdf.line(MARGIN, pdf.get_y(), MARGIN + CONTENT, pdf.get_y())
        pdf.ln(3)
        pdf.set_font("F", "I", 7)
        pdf.set_text_color(*GRAY_SUB)
        pdf.set_x(MARGIN)
        pdf.multi_cell(CONTENT, 3.2, disclaimer)

    pdf.output(str(output_path))
    return output_path


# ═══════════════════════════════════════════════════════════════════════════

def main():
    memo_dir = Path(__file__).resolve().parent / "memos"
    if not memo_dir.exists():
        print(f"Error: {memo_dir} not found", file=sys.stderr)
        sys.exit(1)

    txt_files = sorted(memo_dir.glob("*.txt"))
    if not txt_files:
        print("No .txt files found in memos/", file=sys.stderr)
        sys.exit(1)

    for p in txt_files:
        print(f"  {p.name} ...", end=" ")
        text = p.read_text(encoding="utf-8")
        out = memo_dir / p.with_suffix(".pdf").name
        build_pdf(text, out)
        print(f"-> {out.name}")

    print(f"Done. {len(txt_files)} PDF(s) in {memo_dir}/")


if __name__ == "__main__":
    main()
