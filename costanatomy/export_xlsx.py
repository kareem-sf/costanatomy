"""Pure Python Standard Library OOXML (.xlsx) exporter for CostAnatomy.

ZERO external dependencies (uses only math + re + zipfile + xml.sax.saxutils).
Produces a clean Basic Black & White workbook with LIVE Excel formulas:
  - Sheet 1: Summary & Waterfall
  - Sheet 2: Cost Dissection (with live editable 1/Q Amortization Quantity in E3)
  - Sheet 3: Sensitivity & Sources (with live SUMIFS Confidence Breakdown & Cold-Eye Diagnostics)
"""

from __future__ import annotations

import math
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape


# Illegal XML 1.0 characters: C0 controls (except \t, \n, \r), UTF-16 surrogates, and U+FFFE/U+FFFF
_ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_ILLEGAL_SHEET_CHARS_RE = re.compile(r"[:\\/?*\[\]]")
_WHITESPACE_CTRL_RE = re.compile(r"[\r\n\t]+")
# CWE-1236 spreadsheet formula-injection triggers on untrusted user strings
_FORMULA_TRIGGER_RE = re.compile(r"^(?:[\t\r\n ]*[=+\-@]|[\t\r])")


def _clean_xml_text(value: Any) -> str:
    txt = _ILLEGAL_XML_RE.sub("", str(value))
    return escape(txt, {'"': "&quot;", "'": "&apos;"})


def _clean_user_xml_text(value: Any) -> str:
    """Clean XML 1.0 illegal chars and neutralize leading spreadsheet formula triggers on user text."""
    txt = _ILLEGAL_XML_RE.sub("", str(value))
    if _FORMULA_TRIGGER_RE.match(txt):
        txt = "'" + txt
    return escape(txt, {'"': "&quot;", "'": "&apos;"})


def _clean_sheet_name(name: str) -> str:
    cleaned = _ILLEGAL_SHEET_CHARS_RE.sub("-", _ILLEGAL_XML_RE.sub("", str(name)))
    cleaned = _WHITESPACE_CTRL_RE.sub(" ", cleaned).strip().strip("'")
    cleaned = cleaned[:31].strip().strip("'")
    if not cleaned or cleaned.lower() == "history":
        return "Sheet"
    return cleaned


def _col_letter(idx: int) -> str:
    """Convert 1-based column index to Excel column letters (1 -> A, 27 -> AA)."""
    if idx < 1:
        raise ValueError(f"Column index must be >= 1, got {idx}")
    out: list[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        out.append(chr(65 + rem))
    return "".join(reversed(out))


def _chunked_sum(refs: list[str], prefix: str = "") -> str:
    """Chunk SUM arguments in groups of <=200 so Excel's 255-argument limit is never exceeded."""
    if not refs:
        return "0"
    prefixed = [f"{prefix}{ref}" for ref in refs]
    chunks = [f"SUM({','.join(prefixed[i:i + 200])})" for i in range(0, len(prefixed), 200)]
    return "+".join(chunks)


class _SheetBuilder:
    """Minimal pure-stdlib OOXML worksheet builder supporting inline strings, numbers, and formulas."""

    def __init__(self, name: str, col_widths: list[float], freeze_row: int = 0) -> None:
        self.name = _clean_sheet_name(name)
        self.col_widths = col_widths
        self.freeze_row = freeze_row
        self.rows: list[tuple[int, list[str]]] = []
        self._cur_row = 0

    def next_row(self) -> int:
        self._cur_row += 1
        return self._cur_row

    def add_row(self, cells: list[tuple[str, Any, int]], row_idx: int | None = None) -> int:
        """Add a row of cells.

        Each cell tuple is (kind, value, style_id):
          kind in {
            's'  (trusted template/header inline string),
            'us' (untrusted user inline string — CWE-1236 formula-trigger hardened),
            'n'  (finite number),
            'f'  (formula string without leading '=')
          }
        """
        r = row_idx if row_idx is not None else self.next_row()
        if r > self._cur_row:
            self._cur_row = r
        xml_cells: list[str] = []
        for c_idx, (kind, val, style_id) in enumerate(cells, start=1):
            if val is None or val == "":
                if style_id:
                    xml_cells.append(f'<c r="{_col_letter(c_idx)}{r}" s="{style_id}"/>')
                continue
            ref = f"{_col_letter(c_idx)}{r}"
            if kind == "s":
                txt = _clean_xml_text(val)
                xml_cells.append(
                    f'<c r="{ref}" t="inlineStr" s="{style_id}"><is><t xml:space="preserve">{txt}</t></is></c>'
                )
            elif kind == "us":
                txt = _clean_user_xml_text(val)
                xml_cells.append(
                    f'<c r="{ref}" t="inlineStr" s="{style_id}"><is><t xml:space="preserve">{txt}</t></is></c>'
                )
            elif kind == "n":
                fval = float(val)
                if not math.isfinite(fval):
                    raise ValueError(f"Non-finite numeric value for Excel cell {ref}: {val!r}")
                xml_cells.append(f'<c r="{ref}" s="{style_id}"><v>{repr(fval)}</v></c>')
            elif kind == "f":
                formula = _clean_xml_text(str(val).lstrip("="))
                xml_cells.append(f'<c r="{ref}" s="{style_id}"><f>{formula}</f></c>')
        self.rows.append((r, xml_cells))
        return r

    def to_xml(self) -> str:
        cols_block = ""
        if self.col_widths:
            cols_xml = "".join(
                f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>'
                for i, w in enumerate(self.col_widths, start=1)
            )
            cols_block = f"<cols>{cols_xml}</cols>"
        pane_xml = ""
        if self.freeze_row > 0:
            pane_xml = (
                f'<pane ySplit="{self.freeze_row}" topLeftCell="A{self.freeze_row + 1}" '
                f'activePane="bottomLeft" state="frozen"/>'
            )
        rows_xml = "".join(
            f'<row r="{r}">{"".join(cells)}</row>' for r, cells in self.rows
        )
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f'<sheetViews><sheetView workbookViewId="0">{pane_xml}</sheetView></sheetViews>'
            '<sheetFormatPr defaultRowHeight="18"/>'
            f"{cols_block}"
            f"<sheetData>{rows_xml}</sheetData>"
            "</worksheet>"
        )


# Basic Black & White Stylesheet (includes standard Normal cellStyle & explicit apply* flags)
STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="3">
    <numFmt numFmtId="164" formatCode="#,##0.00"/>
    <numFmt numFmtId="165" formatCode="#,##0.0000"/>
    <numFmt numFmtId="166" formatCode="0.0%"/>
  </numFmts>
  <fonts count="4">
    <font><sz val="10"/><color rgb="FF000000"/><name val="Arial"/></font>
    <font><b/><sz val="13"/><color rgb="FF000000"/><name val="Arial"/></font>
    <font><b/><sz val="10"/><color rgb="FF000000"/><name val="Arial"/></font>
    <font><i/><sz val="9"/><color rgb="FF444444"/><name val="Arial"/></font>
  </fonts>
  <fills count="3">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE5E5E5"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="3">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFCCCCCC"/></left>
      <right style="thin"><color rgb="FFCCCCCC"/></right>
      <top style="thin"><color rgb="FFCCCCCC"/></top>
      <bottom style="thin"><color rgb="FFCCCCCC"/></bottom>
    </border>
    <border>
      <left/><right/><top/>
      <bottom style="medium"><color rgb="FF000000"/></bottom>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="12">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
    <xf numFmtId="0" fontId="2" fillId="0" borderId="2" xfId="0" applyFont="1" applyBorder="1"/>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="2" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="164" fontId="2" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="2" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>
"""


def _write_xlsx_package(sheets: list[_SheetBuilder], output_path: Path) -> None:
    used_lower: set[str] = set()
    unique_names: list[str] = []
    for s in sheets:
        base = _clean_sheet_name(s.name)
        cand = base
        counter = 2
        while cand.lower() in used_lower:
            suffix = f"_{counter}"
            prefix = base[: 31 - len(suffix)].strip().strip("'") or "Sheet"
            cand = f"{prefix}{suffix}"
            counter += 1
        used_lower.add(cand.lower())
        unique_names.append(cand)

    content_types_sheets = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{content_types_sheets}"
        "</Types>"
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    wb_sheets = "".join(
        f'<sheet name="{_clean_xml_text(sname)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, sname in enumerate(unique_names, start=1)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{wb_sheets}</sheets>"
        "</workbook>"
    )

    wb_rels_items = "".join(
        f'<Relationship Id="rId{i}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{wb_rels_items}"
        f'<Relationship Id="rId{len(sheets) + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", STYLES_XML)
        for i, sheet in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet.to_xml())


def export_to_xlsx(result: dict[str, Any], output_path: str | Path) -> Path:
    """Export CostAnatomy engine result to a formula-driven Basic B&W .xlsx workbook."""
    proj = result["project"]
    summ = result["summary"]
    cur = proj["target_currency"]
    unit = proj["item_unit"]
    asker = proj.get("asker_role") or "Main Contractor"
    loc_disp = proj.get("location") or "N/A"
    date_disp = proj.get("analysis_date") or "N/A"
    depth_disp = proj.get("depth_level") or "L2_INDUSTRIAL"
    base_qty = proj.get("analysis_quantity_exact")
    if base_qty is None:
        base_qty = proj["analysis_quantity"]

    s2 = _SheetBuilder(
        "Cost Dissection",
        col_widths=[10, 26, 20, 28, 12, 11, 12, 12, 10, 11, 15, 14, 28],
        freeze_row=4,
    )
    s2.add_row([("s", f"CostAnatomy — Detailed Cost Dissection: {proj['item_name']}", 1)])
    s2.add_row(
        [
            (
                "s",
                f"Asker Role: {asker} (Excl. Asker OH&P) | Unit: 1 {unit} | "
                f"Currency: {cur} | Location: {loc_disp} | Date: {date_disp}",
                11,
            )
        ]
    )
    s2.add_row(
        [
            ("s", "", 0),
            ("s", "Amortization Quantity (Edit E3 for live 1/Q lump-sum scaling):", 8),
            ("s", "", 0),
            ("s", "", 0),
            ("n", base_qty, 6),
            ("us", unit, 4),
        ]
    )
    s2.add_row(
        [
            ("s", "Stage #", 3),
            ("s", "Stage / Line Item", 3),
            ("s", "Actor", 3),
            ("s", "Type / Notes", 3),
            ("s", "Net Qty", 3),
            ("s", "Loss Mult", 3),
            ("s", "Gross Qty", 3),
            ("s", "Unit Cost", 3),
            ("s", "Curr.", 3),
            ("s", "FX Rate", 3),
            ("s", f"Cost ({cur}/{unit})", 3),
            ("s", "Confidence", 3),
            ("s", "Source / Basis", 3),
        ]
    )

    stage_subtotal_rows: dict[str, int] = {}
    stage_rec_tax_rows: list[int] = []
    stage_non_rec_tax_rows: list[int] = []
    stage_margin_rows: list[int] = []
    running_cum_refs: list[str] = []
    emb_rec_comp_exprs: list[str] = []
    emb_non_rec_comp_exprs: list[str] = []

    for st in result["stages"]:
        sid = st["id"]
        first_line_row = s2._cur_row + 1

        # Components — preserve unrounded intermediate precision in E, F, G=E*F, H, J; round K to 2 decimals
        for comp in st["components"]:
            r = s2.next_row()
            cost_basis = comp.get("cost_basis") or "per_unit"
            notes_txt = f"{comp['unit']} ({cost_basis})"
            if comp.get("notes"):
                notes_txt += f" — {comp['notes']}"

            if cost_basis == "lump_sum_amortized" and comp.get("raw_quantity_input") is not None:
                raw_q = repr(float(comp["raw_quantity_input"]))
                conv_m = repr(float(comp.get("conversion_multiplier", 1.0)))
                qty_cell: tuple[str, Any, int] = ("f", f"IF($E$3>0,({raw_q}/$E$3)*{conv_m},0)", 6)
            else:
                qty_cell = ("n", comp["net_qty_per_unit"], 6)

            inc_tax = float(comp.get("includes_tax_pct") or 0.0)
            if inc_tax > 0.0:
                inc_repr = repr(inc_tax)
                if comp.get("tax_recoverable", True) is not False:
                    emb_rec_comp_exprs.append(f"ROUND(G{r}*H{r}*{inc_repr}*J{r},2)")
                else:
                    emb_non_rec_comp_exprs.append(f"ROUND(G{r}*(H{r}-(H{r}/(1+{inc_repr})))*J{r},2)")

            src_txt = comp.get("source_url") or comp.get("as_of")
            src_cell: tuple[str, Any, int] = ("us", src_txt, 4) if src_txt else ("s", "-", 4)

            s2.add_row(
                [
                    ("n", st["order"], 4),
                    ("us", comp["name"], 4),
                    ("us", st["actor"], 4),
                    ("us", notes_txt, 4),
                    qty_cell,
                    ("n", comp["loss_multiplier"], 6),
                    ("f", f"E{r}*F{r}", 6),
                    ("n", comp["unit_cost_native"], 5),
                    ("us", comp["currency"], 4),
                    ("n", comp["fx_rate"], 6),
                    ("f", f"ROUND(G{r}*H{r}*J{r},2)", 5),
                    ("us", comp["confidence"], 4),
                    src_cell,
                ],
                row_idx=r,
            )

        last_comp_row = s2._cur_row
        has_comps = len(st["components"]) > 0

        for adder in st["percentage_adders"]:
            r = s2.next_row()
            if adder["basis"] == "stage_direct":
                base_expr = f"SUM(K{first_line_row}:K{last_comp_row})" if has_comps else "0"
            elif adder["basis"] == "stage_total":
                base_expr = f"SUM(K{first_line_row}:K{r-1})" if r > first_line_row else "0"
            else:
                prev_parts = list(running_cum_refs)
                if r > first_line_row:
                    prev_parts.append(f"SUM(K{first_line_row}:K{r-1})")
                base_expr = _chunked_sum(prev_parts)

            ad_src = adder.get("source_url") or adder.get("as_of")
            ad_src_cell: tuple[str, Any, int] = ("us", ad_src, 4) if ad_src else ("s", "-", 4)

            s2.add_row(
                [
                    ("n", st["order"], 4),
                    ("us", adder["name"], 4),
                    ("us", st["actor"], 4),
                    ("s", f"Adder ({adder['basis']})", 4),
                    ("n", 1, 5),
                    ("n", 1, 5),
                    ("n", 1, 5),
                    ("n", adder["pct"], 7),
                    ("s", "%", 4),
                    ("n", 1, 5),
                    ("f", f"ROUND(({base_expr})*H{r},2)", 5),
                    ("us", adder["confidence"], 4),
                    ad_src_cell,
                ],
                row_idx=r,
            )

        if st.get("margin"):
            m = st["margin"]
            r = s2.next_row()
            stage_margin_rows.append(r)
            if m["basis"] == "stage_direct":
                base_expr = f"SUM(K{first_line_row}:K{last_comp_row})" if has_comps else "0"
            elif m["basis"] == "stage_total":
                base_expr = f"SUM(K{first_line_row}:K{r-1})" if r > first_line_row else "0"
            else:
                prev_parts = list(running_cum_refs)
                if r > first_line_row:
                    prev_parts.append(f"SUM(K{first_line_row}:K{r-1})")
                base_expr = _chunked_sum(prev_parts)

            if m["mode"] == "markup":
                m_formula = f"ROUND(({base_expr})*H{r},2)"
            else:
                m_formula = f"IF(H{r}>=1,NA(),ROUND((({base_expr})/(1-H{r}))-({base_expr}),2))"

            s2.add_row(
                [
                    ("n", st["order"], 4),
                    ("us", m["label"], 4),
                    ("us", st["actor"], 4),
                    ("s", f"{m['mode'].title()} on {m['basis']}", 4),
                    ("n", 1, 5),
                    ("n", 1, 5),
                    ("n", 1, 5),
                    ("n", m["pct"], 7),
                    ("s", "%", 4),
                    ("n", 1, 5),
                    ("f", m_formula, 5),
                    ("us", m["confidence"], 4),
                    ("s", "-", 4),
                ],
                row_idx=r,
            )

        rec_tax_info = None
        if st.get("tax"):
            t = st["tax"]
            if t["recoverable"]:
                rec_tax_info = t
            else:
                r = s2.next_row()
                stage_non_rec_tax_rows.append(r)
                if t["basis"] == "stage_direct":
                    base_expr = f"SUM(K{first_line_row}:K{last_comp_row})" if has_comps else "0"
                elif t["basis"] == "stage_total":
                    base_expr = f"SUM(K{first_line_row}:K{r-1})" if r > first_line_row else "0"
                else:
                    prev_parts = list(running_cum_refs)
                    if r > first_line_row:
                        prev_parts.append(f"SUM(K{first_line_row}:K{r-1})")
                    base_expr = _chunked_sum(prev_parts)
                s2.add_row(
                    [
                        ("n", st["order"], 4),
                        ("us", f"{t['name']} (Non-Recoverable)", 4),
                        ("us", st["actor"], 4),
                        ("s", f"Tax on {t['basis']}", 4),
                        ("n", 1, 5),
                        ("n", 1, 5),
                        ("n", 1, 5),
                        ("n", t["pct"], 7),
                        ("s", "%", 4),
                        ("n", 1, 5),
                        ("f", f"ROUND(({base_expr})*H{r},2)", 5),
                        ("us", t["confidence"], 4),
                        ("s", "-", 4),
                    ],
                    row_idx=r,
                )

        last_net_row = s2._cur_row
        sub_row = s2.next_row()
        sub_formula = f"SUM(K{first_line_row}:K{last_net_row})" if last_net_row >= first_line_row else "0"
        s2.add_row(
            [
                ("n", st["order"], 8),
                ("s", f"SUBTOTAL — {st['name']}", 8),
                ("us", st["actor"], 8),
                ("us", st["stage_type"], 8),
                ("s", "", 8),
                ("s", "", 8),
                ("s", "", 8),
                ("s", "", 8),
                ("us", cur, 8),
                ("s", "", 8),
                ("f", sub_formula, 9),
                ("s", "", 8),
                ("s", "", 8),
            ],
            row_idx=sub_row,
        )
        stage_subtotal_rows[sid] = sub_row
        running_cum_refs.append(f"K{sub_row}")

        if rec_tax_info:
            r = s2.next_row()
            stage_rec_tax_rows.append(r)
            if rec_tax_info["basis"] == "stage_direct":
                base_expr = f"SUM(K{first_line_row}:K{last_comp_row})" if has_comps else "0"
            elif rec_tax_info["basis"] == "stage_total":
                base_expr = f"K{sub_row}"
            else:
                base_expr = _chunked_sum(running_cum_refs)
            s2.add_row(
                [
                    ("n", st["order"], 4),
                    ("us", f"{rec_tax_info['name']} (Recoverable — Excl. from Direct Cost)", 4),
                    ("us", st["actor"], 4),
                    ("s", f"Recoverable tax on {rec_tax_info['basis']}", 4),
                    ("n", 1, 5),
                    ("n", 1, 5),
                    ("n", 1, 5),
                    ("n", rec_tax_info["pct"], 7),
                    ("s", "%", 4),
                    ("n", 1, 5),
                    ("f", f"ROUND(({base_expr})*H{r},2)", 5),
                    ("us", rec_tax_info["confidence"], 4),
                    ("s", "Tracked separately", 4),
                ],
                row_idx=r,
            )

    last_stage_item_row = s2._cur_row
    s2.next_row()
    net_total_row = s2.next_row()
    s2.add_row(
        [
            ("s", "", 8),
            ("s", f"DIRECT COST TO ASKER (Excl. Asker OH&P & Recoverable Tax) [{cur}/{unit}]", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("us", cur, 8),
            ("s", "", 8),
            ("f", _chunked_sum(running_cum_refs), 9),
            ("s", summ["aace_class"], 8),
            ("s", "", 8),
        ],
        row_idx=net_total_row,
    )

    rec_tax_total_row = s2.next_row()
    rec_tax_refs = [f"K{r}" for r in stage_rec_tax_rows]
    s2.add_row(
        [
            ("s", "", 4),
            ("s", f"RECOVERABLE TAX (VAT) [{cur}/{unit}]", 4),
            ("s", "", 4),
            ("s", "", 4),
            ("s", "", 4),
            ("s", "", 4),
            ("s", "", 4),
            ("s", "", 4),
            ("us", cur, 4),
            ("s", "", 4),
            ("f", _chunked_sum(rec_tax_refs), 5),
            ("s", "", 4),
            ("s", "", 4),
        ],
        row_idx=rec_tax_total_row,
    )

    engine_counts_emb_rec_in_gross = (
        not stage_rec_tax_rows
        and float(summ.get("embedded_recoverable_input_tax_per_unit") or 0.0) > 0.0
        and float(summ.get("gross_unit_rate_incl_tax") or 0.0) > float(summ.get("net_unit_rate_ex_recoverable_tax") or 0.0)
    )
    if engine_counts_emb_rec_in_gross and emb_rec_comp_exprs:
        gross_formula = f"K{net_total_row}+{_chunked_sum(emb_rec_comp_exprs)}"
    else:
        gross_formula = f"K{net_total_row}+K{rec_tax_total_row}"

    gross_total_row = s2.next_row()
    s2.add_row(
        [
            ("s", "", 8),
            ("s", f"CASH OUTLAY INCL. RECOVERABLE TAX (Footnote) [{cur}/{unit}]", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("s", "", 8),
            ("us", cur, 8),
            ("s", "", 8),
            ("f", gross_formula, 9),
            ("s", "", 8),
            ("s", "", 8),
        ],
        row_idx=gross_total_row,
    )

    s1 = _SheetBuilder(
        "Summary & Waterfall",
        col_widths=[10, 32, 24, 18, 18, 14],
        freeze_row=0,
    )
    s1.add_row([("s", f"CostAnatomy — {proj['item_name']}", 1)])
    s1.add_row(
        [
            (
                "s",
                f"Asker Role: {asker} (Excl. Asker OH&P) | Location: {loc_disp} | Unit: 1 {unit} | "
                f"Amortization Qty: {proj['analysis_quantity']:,.2f} {unit} | Depth: {depth_disp} | Date: {date_disp}",
                11,
            )
        ]
    )
    if proj.get("specification_summary"):
        s1.add_row([("s", f"Spec: {proj['specification_summary']}", 11)])
    s1.next_row()

    s1.add_row([("s", "Executive Cost Summary", 2)])
    s1.add_row([("s", "Metric", 3), ("s", "Value", 3), ("s", "Unit / Notes", 3)])
    r_net = s1.add_row(
        [
            ("s", "Direct Cost to Asker (Excl. Asker OH&P & Recoverable Tax)", 8),
            ("f", f"'Cost Dissection'!K{net_total_row}", 9),
            ("us", f"{cur}/{unit}", 4),
        ]
    )
    s1.add_row(
        [
            ("s", "Recoverable Tax (VAT)", 4),
            ("f", f"'Cost Dissection'!K{rec_tax_total_row}", 5),
            ("us", f"{cur}/{unit}", 4),
        ]
    )
    s1.add_row(
        [
            ("s", "Cash Outlay Incl. Recoverable Tax (Footnote)", 8),
            ("f", f"'Cost Dissection'!K{gross_total_row}", 9),
            ("us", f"{cur}/{unit}", 4),
        ]
    )

    non_rec_parts: list[str] = [f"'Cost Dissection'!K{r}" for r in stage_non_rec_tax_rows]
    if emb_non_rec_comp_exprs:
        non_rec_parts.append(
            repr(round(float(summ.get("embedded_non_recoverable_input_tax_per_unit") or 0.0), 2))
        )
    s1.add_row(
        [
            ("s", "Non-Recoverable Tax Embedded in Direct Cost", 4),
            ("f", _chunked_sum(non_rec_parts), 5),
            ("us", f"{cur}/{unit}", 4),
        ]
    )

    margin_refs = [f"K{r}" for r in stage_margin_rows]
    margins_formula = _chunked_sum(margin_refs, prefix="'Cost Dissection'!")
    r_marg = s1.add_row(
        [
            ("s", "Upstream Actor Margins Embedded in Direct Cost", 4),
            ("f", margins_formula, 5),
            ("us", f"{cur}/{unit}", 4),
        ]
    )
    s1.add_row(
        [
            ("s", "Margins Share of Direct Cost", 4),
            ("f", f"IF(B{r_net}>0,B{r_marg}/B{r_net},0)", 7),
            ("s", "of Direct Cost", 4),
        ]
    )
    s1.add_row(
        [
            ("s", "Amortization Quantity (Live 1/Q Basis)", 4),
            ("f", "'Cost Dissection'!E3", 6),
            ("us", unit, 4),
        ]
    )
    s1.add_row(
        [
            ("s", "AACE 56R-08 Estimate Class", 4),
            ("s", f"{summ['aace_class']} — {summ['aace_label']}", 4),
            ("s", f"80% CI: {summ['confidence_band_low_pct']:+.0f}% to {summ['confidence_band_high_pct']:+.0f}%", 4),
        ]
    )
    low_mult = round(1.0 + summ["confidence_band_low_pct"] / 100.0, 6)
    high_mult = round(1.0 + summ["confidence_band_high_pct"] / 100.0, 6)
    r_low = s1.add_row(
        [
            ("s", "Confidence Band — Low Rate", 4),
            ("f", f"ROUND(B{r_net}*{low_mult},2)", 5),
            ("us", f"{cur}/{unit}", 4),
        ]
    )
    r_high = s1.add_row(
        [
            ("s", "Confidence Band — High Rate", 4),
            ("f", f"ROUND(B{r_net}*{high_mult},2)", 5),
            ("us", f"{cur}/{unit}", 4),
        ]
    )

    if result.get("market_reconciliation"):
        mr = result["market_reconciliation"]
        s1.next_row()
        s1.add_row([("s", "Independent Market Reality Triangulation (AACE RP 110R-20)", 2)])
        s1.add_row([("s", "Metric", 3), ("s", "Value", 3), ("s", "Status / Notes", 3)])
        r_mlow = s1.add_row([("s", "Independent Market Envelope — Low", 4), ("n", mr["market_low"], 5), ("us", f"{cur}/{unit}", 4)])
        r_mhigh = s1.add_row([("s", "Independent Market Envelope — High", 4), ("n", mr["market_high"], 5), ("us", f"{cur}/{unit}", 4)])
        mkt_status_f = (
            f'IF(B{r_net}<B{r_mlow},"BELOW_MARKET_FLOOR",'
            f'IF(B{r_net}>B{r_mhigh},"ABOVE_MARKET_CEILING","RECONCILED_WITHIN_MARKET"))'
        )
        mkt_pos_f = f"IF((B{r_mhigh}-B{r_mlow})>0,(B{r_net}-B{r_mlow})/(B{r_mhigh}-B{r_mlow}),0.5)"
        s1.add_row([("s", "Position in Market Envelope (%)", 8), ("f", mkt_pos_f, 10), ("f", mkt_status_f, 8)])

    if result.get("quote_check"):
        qc = result["quote_check"]
        s1.next_row()
        s1.add_row([("s", "Optional Single-Quote Sanity Check", 2)])
        s1.add_row([("s", "Metric", 3), ("s", "Value", 3), ("s", "Status / Notes", 3)])
        r_q = s1.add_row([("s", "Provided Quoted Unit Price", 4), ("n", qc["quoted_unit_price"], 5), ("us", f"{cur}/{unit}", 4)])
        r_v = s1.next_row()
        q_status_f = (
            f'IF(B{r_q}<(B{r_net}-B{r_marg}),"BELOW_DIRECT_FLOOR",'
            f'IF(B{r_q}<B{r_low},"BELOW_LOW_BAND",'
            f'IF(B{r_q}>B{r_high},"ABOVE_HIGH_BAND","WITHIN_BAND")))'
        )
        s1.add_row(
            [
                ("s", "Variance (Quoted - Direct Cost)", 8),
                ("f", f"B{r_q}-B{r_net}", 9),
                ("f", q_status_f, 8),
            ],
            row_idx=r_v,
        )
        s1.add_row(
            [
                ("s", "Variance (%)", 8),
                ("f", f"IF(B{r_net}>0,B{r_v}/B{r_net},0)", 10),
                ("s", "Positive = Quote above Direct Cost", 4),
            ]
        )

    s1.next_row()
    s1.add_row([("s", "End-to-End Supply-Chain Waterfall", 2)])
    s1.add_row(
        [
            ("s", "Stage #", 3),
            ("s", "Stage", 3),
            ("s", "Actor", 3),
            ("s", f"Stage Addition ({cur})", 3),
            ("s", f"Cumulative ({cur})", 3),
            ("s", "Share (%)", 3),
        ]
    )
    if result["stages"]:
        wf_first_row = s1._cur_row + 1
        wf_total_row_pred = wf_first_row + len(result["stages"])
        for idx, st in enumerate(result["stages"]):
            r = s1.next_row()
            s2_sub = stage_subtotal_rows[st["id"]]
            cum_formula = f"D{r}" if idx == 0 else f"E{r-1}+D{r}"
            s1.add_row(
                [
                    ("n", st["order"], 4),
                    ("us", st["name"], 4),
                    ("us", st["actor"], 4),
                    ("f", f"'Cost Dissection'!K{s2_sub}", 5),
                    ("f", cum_formula, 5),
                    ("f", f"IF($D${wf_total_row_pred}>0,D{r}/$D${wf_total_row_pred},0)", 7),
                ],
                row_idx=r,
            )
        wf_last_row = s1._cur_row
        s1.add_row(
            [
                ("s", "", 8),
                ("s", "DIRECT COST TO ASKER", 8),
                ("s", "All Upstream Actors", 8),
                ("f", f"SUM(D{wf_first_row}:D{wf_last_row})", 9),
                ("f", f"E{wf_last_row}", 9),
                ("f", f"SUM(F{wf_first_row}:F{wf_last_row})", 10),
            ],
            row_idx=wf_total_row_pred,
        )
    else:
        s1.add_row(
            [
                ("s", "", 8),
                ("s", "DIRECT COST TO ASKER", 8),
                ("s", "All Upstream Actors", 8),
                ("f", "0", 9),
                ("f", "0", 9),
                ("f", "0", 10),
            ]
        )

    s3 = _SheetBuilder(
        "Sensitivity & Sources",
        col_widths=[38, 16, 16, 16, 16, 44],
        freeze_row=0,
    )
    s3.add_row([("s", f"CostAnatomy — Sensitivity & Sources: {proj['item_name']}", 1)])
    s3.next_row()

    s3.add_row([("s", "Top Sensitivity Drivers (Impact on Direct Cost)", 2)])
    s3.add_row(
        [
            ("s", "Driver", 3),
            ("s", "Type", 3),
            ("s", f"-10% ({cur})", 3),
            ("s", f"+10% ({cur})", 3),
            ("s", f"+20% ({cur})", 3),
            ("s", "Interpretation", 3),
        ]
    )
    for drv in result.get("sensitivity") or []:
        s3.add_row(
            [
                ("us", drv["driver"], 4),
                ("us", drv["driver_type"], 4),
                ("n", drv["delta_minus_10_pct"], 5),
                ("n", drv["delta_plus_10_pct"], 5),
                ("n", drv["delta_plus_20_pct"], 5),
                ("s", "Direct + cascading downstream impact", 4),
            ]
        )

    s3.next_row()
    s3.add_row([("s", "Data Confidence Breakdown", 2)])
    s3.add_row([("s", "Confidence Tier", 3), ("s", f"Amount ({cur})", 3), ("s", "Share (%)", 3)])
    for tier in result.get("confidence_breakdown") or {}:
        r_t = s3.next_row()
        if last_stage_item_row >= 5:
            amt_f = (
                f"SUMIFS('Cost Dissection'!$K$5:$K${last_stage_item_row},"
                f"'Cost Dissection'!$L$5:$L${last_stage_item_row},A{r_t},"
                f"'Cost Dissection'!$M$5:$M${last_stage_item_row},\"<>Tracked separately\")"
            )
            shr_f = f"IF('Summary & Waterfall'!$B${r_net}>0,B{r_t}/'Summary & Waterfall'!$B${r_net},0)"
        else:
            amt_f = "0"
            shr_f = "0"
        s3.add_row(
            [
                ("us", tier, 4),
                ("f", amt_f, 5),
                ("f", shr_f, 7),
            ],
            row_idx=r_t,
        )

    s3.next_row()
    s3.add_row([("s", "Cold-Eye Risk & Volatility Diagnostics (AACE RP 31R-03)", 2)])
    s3.add_row([("s", "Diagnostic Code", 3), ("s", "Severity", 3), ("s", "Practitioner Note", 3)])
    diags = result.get("diagnostics") or []
    if diags:
        for dg in diags:
            s3.add_row(
                [
                    ("us", dg.get("code", "DIAGNOSTIC"), 4),
                    ("us", dg.get("severity", "warning"), 4),
                    ("us", dg.get("message", ""), 4),
                ]
            )
    else:
        s3.add_row([("s", "CLEAN", 4), ("s", "ok", 4), ("s", "Zero Cold-Eye warnings triggered.", 4)])

    s3.next_row()
    s3.add_row([("s", "Sources & Provenance Ledger", 2)])
    s3.add_row([("s", "Stage / Component", 3), ("s", "Confidence", 3), ("s", "As Of", 3), ("s", "Source URL / Reference", 3)])
    for src in result.get("sources_ledger") or []:
        as_of_val = src.get("as_of")
        url_val = src.get("source_url")
        s3.add_row(
            [
                ("us", src["item"], 4),
                ("us", src["confidence"], 4),
                ("us", as_of_val, 4) if as_of_val else ("s", "-", 4),
                ("us", url_val, 4) if url_val else ("s", "User/Engineering input", 4),
            ]
        )

    out = Path(output_path)
    _write_xlsx_package([s1, s2, s3], out)
    return out
