"""Pure Python Standard Library OOXML (.xlsx) QS Rate Build-Up exporter for CostAnatomy.

ZERO external dependencies (uses only datetime + math + re + zipfile + xml.sax.saxutils).
Approved #02 Executive Boardroom Workbook:
  - Crisp printable sheets with dark Warm Charcoal (#11100E) executive banner + Burnt Copper (#C45C3A / #D97757)
    accent rule, #FAF8F5 subtle zebra rows, #0044CC editable blue inputs, #166534 cross-sheet links,
    and #ECFDF5 emerald highlight for In-House Direct Labor savings
  - Dynamic row-height auto-sizing and wide merged summary/section bands (zero clipped text)
  - Native OOXML Horizontal BarChart (xl/charts/chart1.xml + drawing rels) visualizing the 6-Pillar
    cost breakdown in Burnt Copper & Warm Charcoal alongside the Executive Summary block
  - Cached <v> values written alongside every <f> formula cell for instant zero-error previewing
  - Clean A4 landscape print setup (fitToWidth=1, repeating print title rows, ECMA-376 RTL/LTR oddFooter)
  - Automatic RTL (<sheetView rightToLeft="1"/> + Arabic UI) for Arabic & Mixed-language items,
    and LTR + English UI for pure English items
  - 3 linked visible worksheets (+ 1 veryHidden _CostAnatomy_Audit provenance sheet):
      1. Rate Build-Up / بطاقة بناء السعر
      2. Market Price Survey / سجل استقصاء السوق
      3. Sensitivity & Audit / الحساسية والتدقيق والمصادر
      4. _CostAnatomy_Audit (veryHidden provenance & copyright audit metadata)
"""

from __future__ import annotations

import datetime
import math
import re
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from xml.sax.saxutils import escape

from ._attribution import (
    AUTHOR_NAME,
    COMMERCIAL_CONTACT,
    COPYRIGHT_NOTICE,
    CREATOR_LABEL,
    LICENSE_SHORT,
    REPOSITORY_URL,
    TOOL_LABEL,
    TOOL_NAME,
    TOOL_VERSION,
    WEBSITE_URL,
    XLSX_COMPANY,
    XLSX_DESCRIPTION,
    XLSX_KEYWORDS,
    XLSX_SUBJECT,
    build_audit_sheet_rows,
    xlsx_print_footer,
    xlsx_sheet_attribution_row,
)
from ._buildup import (
    PILLAR_DEFS,
    format_currency_label,
    format_rate_unit_label,
    format_unit_label,
    get_currency_decimals,
    sanitize_rtl_text,
    wrap_ltr_math,
)


_ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_ILLEGAL_SHEET_CHARS_RE = re.compile(r"[:\\/?*\[\]]")
_WHITESPACE_CTRL_RE = re.compile(r"[\r\n\t]+")
_FORMULA_TRIGGER_RE = re.compile(r"^(?:[\t\r\n \u00a0\u200b\u200e\u200f\ufeff]*[=+\-@]|[\t\r])")
_MAX_OOXML_CELL_CHARS = 32767

# Style IDs in STYLES_XML (Approved #02 Executive Boardroom)
ST_EMPTY = 0
ST_BANNER = 1
ST_META = 2
ST_LEGEND = 3
ST_SECTION = 4
ST_TH = 5
ST_TXT = 6
ST_TXT_CENTER = 7
ST_TXT_ALT = 8
ST_TXT_CENTER_ALT = 9
ST_IN_DEC2 = 10
ST_IN_DEC4 = 11
ST_IN_PCT = 12
ST_IN_DEC2_ALT = 13
ST_IN_DEC4_ALT = 14
ST_IN_PCT_ALT = 15
ST_IN_HIGHLIGHT = 16
ST_F_DEC2 = 17
ST_F_DEC4 = 18
ST_F_PCT = 19
ST_F_DEC2_ALT = 20
ST_F_DEC4_ALT = 21
ST_F_PCT_ALT = 22
ST_LINK_DEC2 = 23
ST_LINK_DEC4 = 24
ST_LINK_DEC2_ALT = 25
ST_LINK_DEC4_ALT = 26
ST_SUB_LBL = 27
ST_SUB_DEC2 = 28
ST_SUB_PCT = 29
ST_TOT_LBL = 30
ST_TOT_DEC2 = 31
ST_TOT_PCT = 32
ST_SAV_LBL = 33
ST_SAV_DEC2 = 34
ST_SAV_PCT = 35
ST_BADGE_PASS = 36
ST_BADGE_WARN = 37
ST_ATTR_FOOT = 38
ST_ATTR_FOOT_RTL = 39
ST_SUB_CENTER = 40
ST_TOT_CENTER = 41


def _clean_xml_text(value: Any) -> str:
    txt = _ILLEGAL_XML_RE.sub("", str(value)).replace("\u2014", "-")
    if len(txt) > _MAX_OOXML_CELL_CHARS:
        txt = txt[:_MAX_OOXML_CELL_CHARS]
    return escape(txt, {'"': "&quot;", "'": "&apos;"})


def _clean_user_xml_text(value: Any) -> str:
    """Clean XML 1.0 illegal chars, enforce 32,767-char OOXML cap, replace em-dashes, and neutralize spreadsheet formula triggers."""
    txt = _ILLEGAL_XML_RE.sub("", str(value)).replace("\u2014", "-")
    if _FORMULA_TRIGGER_RE.match(txt):
        txt = "'" + txt
    if len(txt) > _MAX_OOXML_CELL_CHARS:
        txt = txt[:_MAX_OOXML_CELL_CHARS]
    return escape(txt, {'"': "&quot;", "'": "&apos;"})


def _user_or_dash(val: Any, style_id: int) -> tuple[str, Any, int]:
    """Emit literal placeholder '-' as trusted 's' (never corrupted to "'-"), and untrusted text as 'us'."""
    if val is None:
        return ("s", "-", style_id)
    s = str(val).strip()
    if not s or s == "-":
        return ("s", "-", style_id)
    return ("us", val, style_id)


def _money_numfmt_code(cur_dec: int) -> str:
    d = max(0, min(6, int(cur_dec)))
    if d == 0:
        return "#,##0;(#,##0);&quot;-&quot;"
    zeros = "0" * d
    return f"#,##0.{zeros};(#,##0.{zeros});&quot;-&quot;"


def _chart_numfmt_code(cur_dec: int) -> str:
    d = max(0, min(6, int(cur_dec)))
    return "#,##0" if d == 0 else f"#,##0.{'0' * d}"


def _clean_sheet_name(name: str) -> str:
    cleaned = _ILLEGAL_SHEET_CHARS_RE.sub("-", _ILLEGAL_XML_RE.sub("", str(name)).replace("\u2014", "-"))
    cleaned = _WHITESPACE_CTRL_RE.sub(" ", cleaned).strip().strip("'")
    cleaned = cleaned[:31].strip().strip("'")
    if not cleaned or cleaned.lower() == "history":
        return "Sheet"
    return cleaned


def _quote_sheet(name: str) -> str:
    escaped = name.replace("'", "''")
    return f"'{escaped}'"


def _col_letter(idx: int) -> str:
    if idx < 1:
        raise ValueError(f"Column index must be >= 1, got {idx}")
    out: list[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        out.append(chr(65 + rem))
    return "".join(reversed(out))


_SIMPLE_CELL_REF_RE = re.compile(r"^(\$?[A-Z]{1,3})(\$?)(\d+)$")
_UNPREFIXED_CELL_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_!':.])(\$?[A-Z]{1,3}\$?\d+)\b(?!\()")


def _compact_contiguous_refs(refs: list[str], prefix: str = "") -> list[str]:
    out: list[str] = []
    run_col: str | None = None
    run_dollar: str = ""
    run_start: int = 0
    run_end: int = 0

    def _flush() -> None:
        if run_col is not None:
            if run_start == run_end:
                out.append(f"{prefix}{run_col}{run_dollar}{run_start}")
            else:
                out.append(f"{prefix}{run_col}{run_dollar}{run_start}:{run_col}{run_dollar}{run_end}")

    for ref in refs:
        m = _SIMPLE_CELL_REF_RE.match(ref)
        if m is not None:
            col_s, row_dollar, row_s = m.groups()
            r_num = int(row_s)
            if run_col == col_s and run_dollar == row_dollar and r_num == run_end + 1:
                run_end = r_num
                continue
            _flush()
            run_col = col_s
            run_dollar = row_dollar
            run_start = r_num
            run_end = r_num
        else:
            _flush()
            run_col = None
            out.append(f"{prefix}{ref}")
    _flush()
    return out


def _chunked_sum(refs: list[str], prefix: str = "") -> str:
    """Collapse contiguous single-column cell runs and chunk SUM arguments in groups of <=180 (<255 Excel limit)."""
    if not refs:
        return "0"
    compacted = _compact_contiguous_refs(refs, prefix=prefix)
    chunks = [f"SUM({','.join(compacted[i:i + 180])})" for i in range(0, len(compacted), 180)]
    return "+".join(chunks)


def _calc_row_height(
    pairs: list[tuple[Any, float]],
    min_ht: float = 22.5,
    line_ht: float = 15.0,
    max_ht: float = 128.0,
) -> float:
    """Estimate generous wrapped row height so labels and URLs never clip in Excel or LibreOffice PDF."""
    max_lines = 1
    for val, col_w in pairs:
        txt = str("" if val is None else val).strip()
        if not txt:
            continue
        usable = max(8.0, float(col_w) * 0.80)
        lines = 0
        for part in txt.splitlines():
            lines += max(1, math.ceil(len(part) / usable))
        if lines > max_lines:
            max_lines = lines
    return min(max_ht, max(min_ht, max_lines * line_ht + 10.0))


def _display_ref_url(url: Any, max_len: int = 92) -> str:
    """Make long percent-encoded URLs readable inside Sheet 1/2 reference columns (full URL stays in Sheet 3)."""
    raw = str("" if url is None else url).strip()
    if not raw or raw == "-":
        return "-"
    if raw.startswith("http://") or raw.startswith("https://"):
        try:
            decoded = unquote(raw)
        except (ValueError, TypeError):
            decoded = raw
        if len(decoded) > max_len:
            return decoded[: max_len - 3].rstrip("/") + "..."
        return decoded
    return raw


class _SheetBuilder:
    """Pure-stdlib OOXML worksheet builder with cached formula values, RTL view, A4 print setup, and optional chart drawing."""

    def __init__(
        self,
        name: str,
        col_widths: list[float],
        is_rtl: bool = False,
        freeze_row: int = 0,
        state: str = "visible",
        footer_text: str = "",
        print_title_rows: str = "",
    ) -> None:
        self.name = _clean_sheet_name(name)
        self.col_widths = col_widths
        self.is_rtl = is_rtl
        self.freeze_row = freeze_row
        self.state = state
        self.footer_text = footer_text
        self.print_title_rows = print_title_rows
        self.rows: list[tuple[int, float, list[str]]] = []
        self.merges: list[str] = []
        self.drawing_rid: str = ""
        self._cur_row = 0

    def add_merge(self, cell_range: str) -> None:
        self.merges.append(cell_range)

    def next_row(self) -> int:
        self._cur_row += 1
        return self._cur_row

    def add_row(
        self,
        cells: list[tuple[str, Any, int]],
        row_idx: int | None = None,
        height: float = 22.5,
    ) -> int:
        """Add a row of cells.

        Cell kinds:
          's'  : trusted template string
          'us' : untrusted user string (formula-injection hardened)
          'n'  : finite number
          'f'  : numeric formula tuple (formula_str, cached_float) or plain formula_str
          'fs' : string formula tuple (formula_str, cached_str)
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
                if isinstance(val, tuple):
                    raw_f, cached_v = val
                else:
                    raw_f, cached_v = val, 0.0
                formula = _clean_xml_text(str(raw_f).lstrip("="))
                c_fval = float(cached_v)
                if not math.isfinite(c_fval):
                    c_fval = 0.0
                xml_cells.append(f'<c r="{ref}" s="{style_id}"><f>{formula}</f><v>{repr(c_fval)}</v></c>')
            elif kind == "fs":
                raw_f, cached_s = val if isinstance(val, tuple) else (val, "")
                formula = _clean_xml_text(str(raw_f).lstrip("="))
                c_stxt = _clean_xml_text(cached_s)
                xml_cells.append(f'<c r="{ref}" t="str" s="{style_id}"><f>{formula}</f><v>{c_stxt}</v></c>')
        self.rows.append((r, height, xml_cells))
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
                f'<selection pane="bottomLeft" activeCell="A{self.freeze_row + 1}" '
                f'sqref="A{self.freeze_row + 1}"/>'
            )
        rtl_attr = ' rightToLeft="1"' if self.is_rtl else ""
        sorted_rows = sorted(self.rows, key=lambda item: item[0])
        max_row = sorted_rows[-1][0] if sorted_rows else 1
        max_col = max(len(self.col_widths), 1)
        dim_xml = f'<dimension ref="A1:{_col_letter(max_col)}{max_row}"/>'
        rows_xml = "".join(
            f'<row r="{r}" ht="{ht:.1f}" customHeight="1">{"".join(cells)}</row>'
            for r, ht, cells in sorted_rows
        )
        merge_xml = ""
        if self.merges:
            mc_items = "".join(f'<mergeCell ref="{_clean_xml_text(rng)}"/>' for rng in self.merges)
            merge_xml = f'<mergeCells count="{len(self.merges)}">{mc_items}</mergeCells>'
        hf_xml = ""
        if self.footer_text:
            ft_clean = _clean_xml_text(self.footer_text.replace("&", "&&"))
            if self.is_rtl:
                odd_footer = f"&amp;L&amp;8صفحة &amp;P / &amp;N&amp;R&amp;8{ft_clean}"
            else:
                odd_footer = f"&amp;L&amp;8{ft_clean}&amp;R&amp;8Page &amp;P / &amp;N"
            hf_xml = f'<headerFooter alignWithMargins="1"><oddFooter>{odd_footer}</oddFooter></headerFooter>'
        drawing_xml = f'<drawing r:id="{_clean_xml_text(self.drawing_rid)}"/>' if self.drawing_rid else ""
        rel_ns = ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"' if self.drawing_rid else ""
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"{rel_ns}>'
            '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
            f"{dim_xml}"
            f'<sheetViews><sheetView workbookViewId="0"{rtl_attr} showGridLines="1">{pane_xml}</sheetView></sheetViews>'
            '<sheetFormatPr defaultRowHeight="22.5"/>'
            f"{cols_block}"
            f"<sheetData>{rows_xml}</sheetData>"
            f"{merge_xml}"
            '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.65" header="0.25" footer="0.25"/>'
            '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
            f"{hf_xml}"
            f"{drawing_xml}"
            "</worksheet>"
        )


STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="3">
    <numFmt numFmtId="164" formatCode="#,##0.00;(#,##0.00);&quot;-&quot;"/>
    <numFmt numFmtId="165" formatCode="#,##0.0000;(#,##0.0000);&quot;-&quot;"/>
    <numFmt numFmtId="166" formatCode="0.0%"/>
  </numFmts>
  <fonts count="14">
    <font><sz val="10"/><color rgb="FF11100E"/><name val="Calibri"/></font>
    <font><b/><sz val="14"/><color rgb="FFFAF8F5"/><name val="Calibri"/></font>
    <font><sz val="9.5"/><color rgb="FF4A4843"/><name val="Calibri"/></font>
    <font><i/><sz val="9"/><color rgb="FF666259"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FF11100E"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FFFAF8F5"/><name val="Calibri"/></font>
    <font><sz val="10"/><color rgb="FF0044CC"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FF0044CC"/><name val="Calibri"/></font>
    <font><sz val="10"/><color rgb="FF166534"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FF11100E"/><name val="Calibri"/></font>
    <font><b/><sz val="10.5"/><color rgb="FF11100E"/><name val="Calibri"/></font>
    <font><b/><sz val="10.5"/><color rgb="FF166534"/><name val="Calibri"/></font>
    <font><b/><sz val="9.5"/><color rgb="FFB45309"/><name val="Calibri"/></font>
    <font><sz val="8.5"/><color rgb="FF666259"/><name val="Calibri"/></font>
  </fonts>
  <fills count="10">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF11100E"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF181614"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFAF8F5"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF3EFEA"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEF6E6"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFCEEE8"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFECFDF5"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="9">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFE5E2D9"/></left>
      <right style="thin"><color rgb="FFE5E2D9"/></right>
      <top style="thin"><color rgb="FFE5E2D9"/></top>
      <bottom style="thin"><color rgb="FFE5E2D9"/></bottom>
    </border>
    <border>
      <left style="thin"><color rgb="FF181614"/></left>
      <right style="thin"><color rgb="FF181614"/></right>
      <top style="thin"><color rgb="FF181614"/></top>
      <bottom style="medium"><color rgb="FFC45C3A"/></bottom>
    </border>
    <border>
      <left/><right/><top/>
      <bottom style="medium"><color rgb="FFC45C3A"/></bottom>
    </border>
    <border>
      <left style="medium"><color rgb="FFC45C3A"/></left>
      <right style="medium"><color rgb="FFC45C3A"/></right>
      <top style="medium"><color rgb="FFC45C3A"/></top>
      <bottom style="medium"><color rgb="FFC45C3A"/></bottom>
    </border>
    <border>
      <left style="thin"><color rgb="FFD6D3C9"/></left>
      <right style="thin"><color rgb="FFD6D3C9"/></right>
      <top style="thin"><color rgb="FFC45C3A"/></top>
      <bottom style="double"><color rgb="FFC45C3A"/></bottom>
    </border>
    <border>
      <left style="thin"><color rgb="FFBBF7D0"/></left>
      <right style="thin"><color rgb="FFBBF7D0"/></right>
      <top style="thin"><color rgb="FF166534"/></top>
      <bottom style="double"><color rgb="FF166534"/></bottom>
    </border>
    <border>
      <left/><right/>
      <top style="thin"><color rgb="FFE5E2D9"/></top>
      <bottom/>
    </border>
    <border>
      <left/><right/><top/>
      <bottom style="thin"><color rgb="FFE5E2D9"/></bottom>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="42">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="3" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" indent="1"/></xf>
    <xf numFmtId="0" fontId="2" fillId="4" borderId="8" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="3" fillId="5" borderId="8" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="4" fillId="5" borderId="3" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="0" fontId="5" fillId="3" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="6" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="6" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="6" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="6" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="6" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="6" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="7" fillId="6" borderId="4" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="0" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="8" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="8" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="8" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="8" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="9" fillId="5" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="9" fillId="5" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="9" fillId="5" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="10" fillId="7" borderId="5" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="10" fillId="7" borderId="5" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="10" fillId="7" borderId="5" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="11" fillId="8" borderId="6" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="11" fillId="8" borderId="6" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="11" fillId="8" borderId="6" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="11" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="12" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="13" fillId="4" borderId="7" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="13" fillId="4" borderId="7" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center" readingOrder="2" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="9" fillId="5" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="10" fillId="7" borderId="5" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>
"""


def _build_styles_xml(cur_dec: int = 2) -> str:
    money_fmt = _money_numfmt_code(cur_dec)
    return (
        STYLES_XML.replace(
            'formatCode="#,##0.00;(#,##0.00);&quot;-&quot;"',
            f'formatCode="{money_fmt}"',
            1,
        ).replace(
            '<alignment vertical="center" indent="1"/>',
            '<alignment vertical="center" indent="1" wrapText="1"/>',
            1,
        )
    )


def _build_pillar_barchart_xml(
    chart_title: str,
    cat_formula: str,
    val_formula: str,
    categories: list[str],
    values: list[float],
    series_name: str,
    cur_dec: int = 2,
) -> str:
    """Build native OOXML horizontal BarChart XML in Approved #02 Burnt Copper & Warm Charcoal."""
    chart_fmt = _chart_numfmt_code(cur_dec)
    bar_colors = ["C45C3A", "D97757", "181614", "57534E", "9E9890", "9E470A"]
    dpts_xml = "".join(
        f'<c:dPt><c:idx val="{i}"/><c:invertIfNegative val="0"/>'
        f'<c:spPr><a:solidFill><a:srgbClr val="{bar_colors[i % len(bar_colors)]}"/></a:solidFill>'
        '<a:ln><a:noFill/></a:ln></c:spPr></c:dPt>'
        for i in range(len(categories))
    )
    str_pts = "".join(
        f'<c:pt idx="{i}"><c:v>{_clean_xml_text(cat)}</c:v></c:pt>'
        for i, cat in enumerate(categories)
    )
    num_pts = "".join(
        f'<c:pt idx="{i}"><c:v>{repr(float(val))}</c:v></c:pt>'
        for i, val in enumerate(values)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<c:roundedCorners val="0"/>'
        '<c:chart>'
        '<c:title>'
        '<c:tx><c:rich>'
        '<a:bodyPr/>'
        '<a:lstStyle/>'
        '<a:p><a:pPr><a:defRPr sz="1100" b="1"><a:solidFill><a:srgbClr val="11100E"/></a:solidFill>'
        '<a:latin typeface="Calibri"/></a:defRPr></a:pPr>'
        f'<a:r><a:rPr lang="en-US" sz="1100" b="1"><a:solidFill><a:srgbClr val="11100E"/></a:solidFill>'
        f'<a:latin typeface="Calibri"/></a:rPr><a:t>{_clean_xml_text(chart_title)}</a:t></a:r>'
        '</a:p></c:rich></c:tx>'
        '<c:overlay val="0"/>'
        '</c:title>'
        '<c:autoTitleDeleted val="0"/>'
        '<c:plotArea>'
        '<c:layout/>'
        '<c:barChart>'
        '<c:barDir val="bar"/>'
        '<c:grouping val="clustered"/>'
        '<c:varyColors val="0"/>'
        '<c:ser>'
        '<c:idx val="0"/>'
        '<c:order val="0"/>'
        f'<c:tx><c:v>{_clean_xml_text(series_name)}</c:v></c:tx>'
        '<c:spPr><a:solidFill><a:srgbClr val="C45C3A"/></a:solidFill><a:ln><a:noFill/></a:ln></c:spPr>'
        '<c:invertIfNegative val="0"/>'
        f'{dpts_xml}'
        '<c:dLbls>'
        f'<c:numFmt formatCode="{chart_fmt}" sourceLinked="0"/>'
        '<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="850" b="1">'
        '<a:solidFill><a:srgbClr val="11100E"/></a:solidFill><a:latin typeface="Calibri"/></a:defRPr></a:pPr>'
        '<a:endParaRPr lang="en-US"/></a:p></c:txPr>'
        '<c:dLblPos val="outEnd"/>'
        '<c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/>'
        '<c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/>'
        '</c:dLbls>'
        '<c:cat><c:strRef>'
        f'<c:f>{_clean_xml_text(cat_formula)}</c:f>'
        f'<c:strCache><c:ptCount val="{len(categories)}"/>{str_pts}</c:strCache>'
        '</c:strRef></c:cat>'
        '<c:val><c:numRef>'
        f'<c:f>{_clean_xml_text(val_formula)}</c:f>'
        f'<c:numCache><c:formatCode>{chart_fmt}</c:formatCode><c:ptCount val="{len(values)}"/>{num_pts}</c:numCache>'
        '</c:numRef></c:val>'
        '</c:ser>'
        '<c:gapWidth val="55"/>'
        '<c:axId val="10101"/>'
        '<c:axId val="10102"/>'
        '</c:barChart>'
        '<c:catAx>'
        '<c:axId val="10101"/>'
        '<c:scaling><c:orientation val="maxMin"/></c:scaling>'
        '<c:delete val="0"/>'
        '<c:axPos val="l"/>'
        '<c:numFmt formatCode="General" sourceLinked="1"/>'
        '<c:majorTickMark val="none"/>'
        '<c:minorTickMark val="none"/>'
        '<c:tickLblPos val="nextTo"/>'
        '<c:spPr><a:ln w="9525"><a:solidFill><a:srgbClr val="D6D3C9"/></a:solidFill></a:ln></c:spPr>'
        '<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="850">'
        '<a:solidFill><a:srgbClr val="181614"/></a:solidFill><a:latin typeface="Calibri"/></a:defRPr></a:pPr>'
        '<a:endParaRPr lang="en-US"/></a:p></c:txPr>'
        '<c:crossAx val="10102"/>'
        '<c:crosses val="autoZero"/>'
        '<c:auto val="1"/>'
        '<c:lblAlgn val="ctr"/>'
        '<c:lblOffset val="100"/>'
        '</c:catAx>'
        '<c:valAx>'
        '<c:axId val="10102"/>'
        '<c:scaling><c:orientation val="minMax"/></c:scaling>'
        '<c:delete val="0"/>'
        '<c:axPos val="b"/>'
        '<c:majorGridlines><c:spPr><a:ln w="6350"><a:solidFill><a:srgbClr val="E6E3D8"/></a:solidFill></a:ln></c:spPr></c:majorGridlines>'
        '<c:numFmt formatCode="#,##0" sourceLinked="0"/>'
        '<c:majorTickMark val="none"/>'
        '<c:minorTickMark val="none"/>'
        '<c:tickLblPos val="nextTo"/>'
        '<c:spPr><a:ln><a:noFill/></a:ln></c:spPr>'
        '<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="800">'
        '<a:solidFill><a:srgbClr val="666259"/></a:solidFill><a:latin typeface="Calibri"/></a:defRPr></a:pPr>'
        '<a:endParaRPr lang="en-US"/></a:p></c:txPr>'
        '<c:crossAx val="10101"/>'
        '<c:crosses val="autoZero"/>'
        '<c:crossBetween val="between"/>'
        '</c:valAx>'
        '<c:spPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln><a:noFill/></a:ln></c:spPr>'
        '</c:plotArea>'
        '<c:plotVisOnly val="1"/>'
        '<c:dispBlanksAs val="gap"/>'
        '</c:chart>'
        '<c:spPr><a:solidFill><a:srgbClr val="FAF8F5"/></a:solidFill>'
        '<a:ln w="12700"><a:solidFill><a:srgbClr val="D6D3C9"/></a:solidFill></a:ln></c:spPr>'
        '</c:chartSpace>'
    )


def _build_drawing_xml(
    from_col: int,
    from_row: int,
    to_col: int,
    to_row: int,
    chart_rid: str = "rId1",
) -> str:
    """Build xl/drawings/drawing1.xml anchoring the native OOXML BarChart cleanly beside Executive Summary."""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<xdr:twoCellAnchor>'
        f'<xdr:from><xdr:col>{from_col}</xdr:col><xdr:colOff>114300</xdr:colOff>'
        f'<xdr:row>{from_row}</xdr:row><xdr:rowOff>38100</xdr:rowOff></xdr:from>'
        f'<xdr:to><xdr:col>{to_col}</xdr:col><xdr:colOff>0</xdr:colOff>'
        f'<xdr:row>{to_row}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
        '<xdr:graphicFrame macro="">'
        '<xdr:nvGraphicFramePr>'
        '<xdr:cNvPr id="2" name="CostAnatomy 6-Pillar Breakdown"/>'
        '<xdr:cNvGraphicFramePr/>'
        '</xdr:nvGraphicFramePr>'
        '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
        f'<c:chart r:id="{_clean_xml_text(chart_rid)}"/>'
        '</a:graphicData></a:graphic>'
        '</xdr:graphicFrame>'
        '<xdr:clientData/>'
        '</xdr:twoCellAnchor>'
        '</xdr:wsDr>'
    )


def _build_core_props_xml(title: str, created_iso: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f"<dc:title>{_clean_xml_text(title)}</dc:title>"
        f"<dc:subject>{_clean_xml_text(XLSX_SUBJECT)}</dc:subject>"
        f"<dc:creator>{_clean_xml_text(CREATOR_LABEL)}</dc:creator>"
        f"<cp:keywords>{_clean_xml_text(XLSX_KEYWORDS)}</cp:keywords>"
        f"<dc:description>{_clean_xml_text(XLSX_DESCRIPTION)}</dc:description>"
        f"<cp:lastModifiedBy>{_clean_xml_text(TOOL_LABEL)}</cp:lastModifiedBy>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{_clean_xml_text(created_iso)}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{_clean_xml_text(created_iso)}</dcterms:modified>'
        "</cp:coreProperties>"
    )


def _build_app_props_xml(sheet_names: list[str]) -> str:
    lpstr_items = "".join(f"<vt:lpstr>{_clean_xml_text(nm)}</vt:lpstr>" for nm in sheet_names)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        f"<Application>{_clean_xml_text(TOOL_LABEL)}</Application>"
        "<DocSecurity>0</DocSecurity>"
        "<ScaleCrop>false</ScaleCrop>"
        "<HeadingPairs>"
        '<vt:vector size="2" baseType="variant">'
        "<vt:variant><vt:lpstr>Worksheets</vt:lpstr></vt:variant>"
        f"<vt:variant><vt:i4>{len(sheet_names)}</vt:i4></vt:variant>"
        "</vt:vector>"
        "</HeadingPairs>"
        "<TitlesOfParts>"
        f'<vt:vector size="{len(sheet_names)}" baseType="lpstr">{lpstr_items}</vt:vector>'
        "</TitlesOfParts>"
        f"<Company>{_clean_xml_text(XLSX_COMPANY)}</Company>"
        "<LinksUpToDate>false</LinksUpToDate>"
        "<SharedDoc>false</SharedDoc>"
        "<HyperlinksChanged>false</HyperlinksChanged>"
        "</Properties>"
    )


def _build_custom_props_xml(custom_props: list[tuple[str, str]]) -> str:
    items = "".join(
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" '
        f'pid="{pid}" name="{_clean_xml_text(k)}">'
        f"<vt:lpwstr>{_clean_xml_text(v)}</vt:lpwstr>"
        "</property>"
        for pid, (k, v) in enumerate(custom_props, start=2)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        f"{items}"
        "</Properties>"
    )


def _append_sheet_attribution_row(sheet: _SheetBuilder, is_rtl: bool) -> None:
    """Append a sleek, unobtrusive bottom copyright/attribution row merged across the full sheet width."""
    if sheet.rows:
        sheet._cur_row = max(sheet._cur_row, max(r for r, _, _ in sheet.rows))
    sheet.next_row()
    ncols = max(len(sheet.col_widths), 1)
    attr_txt = xlsx_sheet_attribution_row(is_rtl)
    st_foot = ST_ATTR_FOOT_RTL if is_rtl else ST_ATTR_FOOT
    r_attr = sheet.add_row(
        [("s", attr_txt, st_foot)] + [("s", "", st_foot)] * (ncols - 1),
        height=22.0,
    )
    if ncols > 1:
        sheet.add_merge(f"A{r_attr}:{_col_letter(ncols)}{r_attr}")


def _write_xlsx_package(
    sheets: list[_SheetBuilder],
    output_path: Path,
    doc_title: str = XLSX_SUBJECT,
    created_iso: str = "",
    custom_props: list[tuple[str, str]] | None = None,
    chart_bundle: dict[str, Any] | None = None,
    styles_xml: str = STYLES_XML,
) -> None:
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

    ts_iso = created_iso or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core_xml = _build_core_props_xml(doc_title, ts_iso)
    app_xml = _build_app_props_xml(unique_names)
    custom_xml = _build_custom_props_xml(custom_props or [])

    content_types_sheets = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    content_types_chart = ""
    if chart_bundle is not None:
        content_types_chart = (
            '<Override PartName="/xl/drawings/drawing1.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>'
            '<Override PartName="/xl/charts/chart1.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
        )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/docProps/core.xml" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        '<Override PartName="/docProps/custom.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{content_types_sheets}"
        f"{content_types_chart}"
        "</Types>"
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
        'Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" '
        'Target="docProps/app.xml"/>'
        '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" '
        'Target="docProps/custom.xml"/>'
        "</Relationships>"
    )

    wb_sheets_parts: list[str] = []
    defined_names_parts: list[str] = []
    for i, (sname, sh) in enumerate(zip(unique_names, sheets), start=1):
        state_attr = f' state="{_clean_xml_text(sh.state)}"' if sh.state and sh.state != "visible" else ""
        wb_sheets_parts.append(f'<sheet name="{_clean_xml_text(sname)}" sheetId="{i}"{state_attr} r:id="rId{i}"/>')
        if sh.print_title_rows and sh.state == "visible":
            qname = _quote_sheet(sname)
            defined_names_parts.append(
                f'<definedName name="_xlnm.Print_Titles" localSheetId="{i - 1}">'
                f"{_clean_xml_text(f'{qname}!{sh.print_title_rows}')}</definedName>"
            )
    wb_sheets = "".join(wb_sheets_parts)
    defined_names_xml = (
        f"<definedNames>{''.join(defined_names_parts)}</definedNames>" if defined_names_parts else ""
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<bookViews><workbookView activeTab="0"/></bookViews>'
        f"<sheets>{wb_sheets}</sheets>"
        f"{defined_names_xml}"
        '<calcPr calcId="191029" fullCalcOnLoad="1"/>'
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
        zf.writestr("docProps/core.xml", core_xml)
        zf.writestr("docProps/app.xml", app_xml)
        zf.writestr("docProps/custom.xml", custom_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles_xml)
        for i, sheet in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet.to_xml())
        if chart_bundle is not None:
            sh_idx = int(chart_bundle["sheet_idx"])
            sh_rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" '
                'Target="../drawings/drawing1.xml"/>'
                "</Relationships>"
            )
            dr_rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" '
                'Target="../charts/chart1.xml"/>'
                "</Relationships>"
            )
            zf.writestr(f"xl/worksheets/_rels/sheet{sh_idx}.xml.rels", sh_rels)
            zf.writestr("xl/drawings/drawing1.xml", chart_bundle["drawing_xml"])
            zf.writestr("xl/drawings/_rels/drawing1.xml.rels", dr_rels)
            zf.writestr("xl/charts/chart1.xml", chart_bundle["chart_xml"])


def export_to_xlsx(result: dict[str, Any], output_path: str | Path) -> Path:
    """Export CostAnatomy engine result to a 3-sheet QS Rate Build-Up .xlsx workbook plus a veryHidden _CostAnatomy_Audit provenance sheet."""
    proj = result["project"]
    summ = result["summary"]
    is_rtl = bool(proj.get("is_rtl", False))

    cur = proj["target_currency"]
    cur_dec = int(proj.get("currency_decimals", get_currency_decimals(cur)))
    calc_dec = int(proj.get("calc_decimals", cur_dec))
    unit = proj["item_unit"]
    eng_unit = proj.get("engineering_unit") or unit
    eng_factor = float(proj.get("engineering_to_boq_factor", 1.0))
    asker = proj.get("asker_role") or ("المقاول الرئيسي" if is_rtl else "Main Contractor")
    loc_disp = proj.get("location") or ("غير محدد" if is_rtl else "N/A")
    date_disp = proj.get("analysis_date") or ("غير محدد" if is_rtl else "N/A")
    base_qty = float(proj.get("analysis_quantity_exact", proj["analysis_quantity"]))

    # Dynamic minimum numeric column width so high-nominal currencies (VND, IDR, JPY, EGP billions) never clip to ###
    max_num_mag = max(
        abs(float(summ.get("total_project_gross_cost") or 0.0)),
        abs(float(summ.get("gross_unit_rate_incl_tax") or 0.0)),
        abs(float(summ.get("net_unit_rate_ex_recoverable_tax") or 0.0)),
        1.0,
    )
    est_num_chars = len(f"{max_num_mag:,.{cur_dec}f}") + 4
    dyn_num_w = float(min(30, max(18, est_num_chars)))

    cur_disp = format_currency_label(cur, is_rtl)
    unit_disp = format_unit_label(unit, is_rtl)
    eng_unit_disp = format_unit_label(eng_unit, is_rtl)
    boq_rate_disp = format_rate_unit_label(cur, unit, is_rtl)
    eng_rate_disp = format_rate_unit_label(cur, eng_unit, is_rtl)

    def _loc_txt(val: Any) -> str:
        return sanitize_rtl_text(val) if is_rtl else str(val or "")

    def _z(alt: bool, normal_st: int, alt_st: int) -> int:
        return alt_st if alt else normal_st

    s1_title = "بطاقة بناء السعر" if is_rtl else "Rate Build-Up"
    s2_title = "سجل استقصاء السوق" if is_rtl else "Market Price Survey"
    s3_title = "الحساسية والتدقيق والمصادر" if is_rtl else "Sensitivity & Audit"
    s1_q = _quote_sheet(s1_title)
    s2_q = _quote_sheet(s2_title)
    sheet_footer = xlsx_print_footer(is_rtl)

    # Pre-compute stage recoverable tax coverage so unbundled Material+Labor VAT matches engine.py
    def _stage_taxes_list(st_obj: dict[str, Any]) -> list[dict[str, Any]]:
        if isinstance(st_obj.get("taxes"), list):
            return [tx for tx in st_obj["taxes"] if isinstance(tx, dict)]
        if isinstance(st_obj.get("tax"), dict):
            return [st_obj["tax"]]
        return []

    has_cum_rec_tax_any = any(
        tx.get("recoverable", True) and tx.get("basis") == "cumulative_cost"
        for st_obj in result["stages"]
        for tx in _stage_taxes_list(st_obj)
    )
    stage_has_own_rec_tax_map: dict[str, bool] = {
        st_obj["id"]: any(tx.get("recoverable", True) for tx in _stage_taxes_list(st_obj))
        for st_obj in result["stages"]
    }

    audit_overflow_rows: list[tuple[int, str, float]] = []
    _audit_q = _quote_sheet("_CostAnatomy_Audit")

    def _alloc_audit_overflow_sum(refs: list[str], prefix: str, total_cached: float) -> str:
        raw_compacted = _compact_contiguous_refs(refs, prefix="")
        if not raw_compacted:
            return "0"
        qualified: list[str] = []
        for item in raw_compacted:
            if not prefix:
                qualified.append(item)
            else:
                qualified.append(_UNPREFIXED_CELL_TOKEN_RE.sub(lambda m: f"{prefix}{m.group(1)}", item))

        batches: list[list[str]] = []
        cur_batch: list[str] = []
        cur_chars = 5  # len("SUM()")
        for q_expr in qualified:
            add_len = len(q_expr) + (1 if cur_batch else 0)
            if cur_batch and (len(cur_batch) >= 140 or cur_chars + add_len > 4500):
                batches.append(cur_batch)
                cur_batch = [q_expr]
                cur_chars = 5 + len(q_expr)
            else:
                cur_batch.append(q_expr)
                cur_chars += add_len
        if cur_batch:
            batches.append(cur_batch)

        start_r = 50 + len(audit_overflow_rows)
        per_chunk_cached = total_cached / float(max(1, len(batches)))
        for batch in batches:
            r_idx = 50 + len(audit_overflow_rows)
            f_chunk = f"SUM({','.join(batch)})"
            audit_overflow_rows.append((r_idx, f_chunk, per_chunk_cached))
        end_r = 50 + len(audit_overflow_rows) - 1
        if start_r == end_r:
            return f"{_audit_q}!C{start_r}"
        return f"SUM({_audit_q}!C{start_r}:C{end_r})"

    # -------------------------------------------------------------------------
    # STEP A: Collect all Market Price Survey entries & build Sheet 2 first
    # -------------------------------------------------------------------------
    survey_entries: list[dict[str, Any]] = []
    fx_rates = result.get("fx_rates") or {}
    for fx_cur in sorted(fx_rates.keys()):
        norm_fx = fx_cur.strip().upper()
        fx_src = norm_fx
        for sep in ("_", "/", "-"):
            suffix = f"{sep}{cur}"
            if norm_fx.endswith(suffix) and len(norm_fx) > len(suffix):
                fx_src = norm_fx[: -len(suffix)]
                break
        if fx_src == cur:
            continue
        fx_entry = fx_rates[fx_cur]
        fx_val = float(fx_entry["rate"] if isinstance(fx_entry, dict) else fx_entry)
        fx_url = fx_entry.get("source_url", "") if isinstance(fx_entry, dict) else ""
        fx_dt = fx_entry.get("as_of", "") if isinstance(fx_entry, dict) else ""
        fx_disp = format_currency_label(fx_src, is_rtl)
        survey_entries.append(
            {
                "key": f"fx::{norm_fx}",
                "alt_keys": [f"fx::{fx_src}"] if fx_src != norm_fx else [],
                "label": f"سعر الصرف ({fx_disp} مقابل {cur_disp})" if is_rtl else f"FX Rate ({fx_src} to {cur})",
                "unit": f"{cur_disp} لكل {fx_disp}" if is_rtl else f"{cur}/{fx_src}",
                "currency": cur_disp,
                "raw_quotes": [fx_val],
                "override_raw_uc": None,
                "disc_pct": 0.0,
                "rec_vat_pct": 0.0,
                "net_mean_cached": fx_val,
                "as_of": fx_dt or date_disp,
                "source_url": fx_url or "-",
            }
        )

    for st in result["stages"]:
        for comp in st["components"]:
            cid = comp["id"]
            cname = _loc_txt(comp["name"])
            ccur = comp["currency"]
            ccur_disp = format_currency_label(ccur, is_rtl)
            disc = float(comp.get("commercial_discount_pct") or 0.0)
            inc_tax = float(comp.get("includes_tax_pct") or 0.0)
            tax_rec = bool(comp.get("tax_recoverable", True))
            rec_vat_strip = inc_tax if tax_rec else 0.0
            ps = comp.get("price_survey") or {}
            bu = comp.get("buildup")

            if isinstance(bu, dict) and bu.get("type") == "crew_productivity":
                for m_idx, m in enumerate(bu["crew"]):
                    m_quotes = [float(x) for x in (m.get("quotes") or [m["daily_wage_mean"]])]
                    m_q_mean = sum(m_quotes) / float(len(m_quotes))
                    m_used = float(m["daily_wage_mean"])
                    m_override = m_used if abs(m_used - m_q_mean) > 1e-9 else None
                    m_net = (m_used * (1.0 - disc)) / (1.0 + rec_vat_strip)
                    survey_entries.append(
                        {
                            "key": f"crew::{cid}::{m_idx}",
                            "label": f"{cname} - {_loc_txt(m['role'])}",
                            "unit": "يوم" if is_rtl else "day",
                            "currency": ccur_disp,
                            "raw_quotes": m_quotes,
                            "override_raw_uc": m_override,
                            "disc_pct": disc,
                            "rec_vat_pct": rec_vat_strip,
                            "net_mean_cached": m_net,
                            "as_of": m.get("as_of") or comp.get("as_of") or "-",
                            "source_url": m.get("source_url") or comp.get("source_url") or "-",
                        }
                    )
            elif isinstance(bu, dict) and bu.get("type") == "equipment_productivity":
                r_quotes = [float(x) for x in (bu.get("rental_quotes") or [bu["daily_rental_mean"]])]
                r_q_mean = sum(r_quotes) / float(len(r_quotes))
                r_used = float(bu["daily_rental_mean"])
                r_override = r_used if abs(r_used - r_q_mean) > 1e-9 else None
                r_net = (r_used * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"equip::{cid}",
                        "label": (f"إيجار يومي: {cname}" if is_rtl else f"Daily Rental: {cname}"),
                        "unit": "يوم" if is_rtl else "day",
                        "currency": ccur_disp,
                        "raw_quotes": r_quotes,
                        "override_raw_uc": r_override,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": r_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            elif isinstance(bu, dict) and bu.get("type") == "freight_trip":
                t_quotes = [float(x) for x in (bu.get("trip_quotes") or [bu["trip_cost_mean"]])]
                t_q_mean = sum(t_quotes) / float(len(t_quotes))
                t_used = float(bu["trip_cost_mean"])
                t_override = t_used if abs(t_used - t_q_mean) > 1e-9 else None
                t_net = (t_used * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"freight::{cid}",
                        "label": (f"نولون النقلة: {cname}" if is_rtl else f"Trip Freight: {cname}"),
                        "unit": "نقلة" if is_rtl else "trip",
                        "currency": ccur_disp,
                        "raw_quotes": t_quotes,
                        "override_raw_uc": t_override,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": t_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            elif isinstance(bu, dict) and bu.get("type") == "worker_allowance":
                w_quotes = [float(x) for x in (bu.get("period_quotes") or [bu["period_cost_mean"]])]
                w_q_mean = sum(w_quotes) / float(len(w_quotes))
                w_used = float(bu["period_cost_mean"])
                w_override = w_used if abs(w_used - w_q_mean) > 1e-9 else None
                w_net = (w_used * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"allow::{cid}",
                        "label": cname,
                        "unit": format_unit_label(bu.get("period_unit") or comp["unit"], is_rtl),
                        "currency": ccur_disp,
                        "raw_quotes": w_quotes,
                        "override_raw_uc": w_override,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": w_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            elif isinstance(bu, dict) and bu.get("type") == "overtime_shift":
                ot_quotes = [float(x) for x in (bu.get("wage_quotes") or [bu["crew_daily_wage_mean"]])]
                ot_q_mean = sum(ot_quotes) / float(len(ot_quotes))
                ot_used = float(bu["crew_daily_wage_mean"])
                ot_override = ot_used if abs(ot_used - ot_q_mean) > 1e-9 else None
                ot_net = (ot_used * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"ot::{cid}",
                        "label": (f"أجر الطاقم المرجعي للسهرة: {cname}" if is_rtl else f"Reference Crew Wage: {cname}"),
                        "unit": "يوم" if is_rtl else "day",
                        "currency": ccur_disp,
                        "raw_quotes": ot_quotes,
                        "override_raw_uc": ot_override,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": ot_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            else:
                raw_uc_exact_f = float(comp.get("raw_unit_cost_exact", comp["raw_unit_cost_input"]))
                raw_q_ps = [float(x) for x in (ps.get("raw_quotes") or [raw_uc_exact_f])]
                if len(raw_q_ps) == 1:
                    raw_q = [raw_uc_exact_f]
                    c_override = None
                else:
                    raw_q = raw_q_ps
                    q_avg = sum(raw_q) / float(len(raw_q))
                    c_override = raw_uc_exact_f if abs(raw_uc_exact_f - q_avg) > 1e-9 else None
                survey_entries.append(
                    {
                        "key": f"comp::{cid}",
                        "label": cname,
                        "unit": format_unit_label(comp["unit"], is_rtl),
                        "currency": ccur_disp,
                        "raw_quotes": raw_q,
                        "override_raw_uc": c_override,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": float(comp["unit_cost_native"]),
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )

    max_q_len = max([3] + [len(e["raw_quotes"]) for e in survey_entries])
    n_qcols = max_q_len

    s2_widths = [6.0, 38.0, 12.0, 10.0] + [max(14.0, dyn_num_w - 2.0)] * n_qcols + [max(14.0, dyn_num_w - 2.0), max(14.0, dyn_num_w - 2.0), max(15.0, dyn_num_w - 1.0), 12.0, 14.0, dyn_num_w, 13.0, 42.0]
    s2_last_col = _col_letter(len(s2_widths))
    s2 = _SheetBuilder(
        s2_title,
        col_widths=s2_widths,
        is_rtl=is_rtl,
        freeze_row=4,
        footer_text=sheet_footer,
        print_title_rows="$1:$4",
    )

    s2_banner = (
        f"سجل استقصاء أسعار السوق والنطاق والمتوسط الحسابي: {_loc_txt(proj['item_name'])}"
        if is_rtl
        else f"Market Price Survey, Range & Arithmetic Mean Ledger: {proj['item_name']}"
    )
    s2_note = (
        "الأرقام باللون الأزرق عروض أسعار قابلة للتعديل، ويتم احتساب الأدنى والأعلى والمتوسط الحسابي والسعر الصافي تلقائياً وتغذية بطاقة بناء السعر."
        if is_rtl
        else "Blue cells are editable market quotes; Min, Max, Arithmetic Mean, and Net Ex-VAT rates recalculate automatically into the Rate Build-Up sheet."
    )
    s2.add_row([("us", s2_banner, ST_BANNER)] + [("s", "", ST_BANNER)] * (len(s2_widths) - 1), height=34.0)
    s2.add_merge(f"A1:{s2_last_col}1")
    s2.add_row([("s", s2_note, ST_META)] + [("s", "", ST_META)] * (len(s2_widths) - 1), height=24.0)
    s2.add_merge(f"A2:{s2_last_col}2")
    s2.add_row([], height=10.0)

    q_headers = [(f"عرض {i}" if is_rtl else f"Quote {i}") for i in range(1, n_qcols + 1)]
    if is_rtl:
        s2_th = (
            ["#", "المدخل الأولي", "الوحدة", "العملة"]
            + q_headers
            + [
                "الحد الأدنى",
                "الحد الأعلى",
                "المتوسط الحسابي",
                "خصم تجاري",
                "ض.ق.م مستردة مدمجة",
                "السعر الصافي المعتمد",
                "التاريخ",
                "المصدر المرجعي",
            ]
        )
    else:
        s2_th = (
            ["#", "Primary Input", "Unit", "Curr."]
            + q_headers
            + [
                "Min Quote",
                "Max Quote",
                "Market Mean",
                "Trade Disc.",
                "Embedded VAT",
                "Approved Net Rate",
                "Date",
                "Source Reference",
            ]
        )
    s2.add_row([("s", h, ST_TH) for h in s2_th], height=28.0)

    col_q_start = 5  # E
    col_min = 4 + n_qcols + 1
    col_max = col_min + 1
    col_mean = col_min + 2
    col_disc = col_min + 3
    col_vat = col_min + 4
    col_net = col_min + 5
    net_col_ltr = _col_letter(col_net)
    mean_col_ltr = _col_letter(col_mean)
    disc_col_ltr = _col_letter(col_disc)
    vat_col_ltr = _col_letter(col_vat)

    s2_net_ref_by_key: dict[str, tuple[str, float]] = {}
    for idx, entry in enumerate(survey_entries, start=1):
        r = s2.next_row()
        alt = (idx % 2 == 0)
        q_list = entry["raw_quotes"]
        st_in4 = _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)
        st_in_pct = _z(alt, ST_IN_PCT, ST_IN_PCT_ALT)
        st_f4 = _z(alt, ST_F_DEC4, ST_F_DEC4_ALT)
        st_txt = _z(alt, ST_TXT, ST_TXT_ALT)
        st_ctr = _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)

        q_cells: list[tuple[str, Any, int]] = []
        for q_i in range(n_qcols):
            if q_i < len(q_list):
                q_cells.append(("n", q_list[q_i], st_in4))
            else:
                q_cells.append(("s", "", st_in4))

        q_range = f"{_col_letter(col_q_start)}{r}:{_col_letter(col_q_start + len(q_list) - 1)}{r}"
        q_min_v = min(q_list)
        q_max_v = max(q_list)
        q_mean_v = sum(q_list) / float(len(q_list))
        override_uc = entry.get("override_raw_uc")
        base_rate_expr = repr(float(override_uc)) if override_uc is not None else f"{mean_col_ltr}{r}"
        net_f = f"({base_rate_expr}*(1-{disc_col_ltr}{r}))/(1+{vat_col_ltr}{r})"

        row_cells: list[tuple[str, Any, int]] = [
            ("n", idx, st_ctr),
            ("us", entry["label"], st_txt),
            _user_or_dash(entry["unit"], st_ctr),
            _user_or_dash(entry["currency"], st_ctr),
            *q_cells,
            ("f", (f"MIN({q_range})", q_min_v), st_f4),
            ("f", (f"MAX({q_range})", q_max_v), st_f4),
            ("f", (f"AVERAGE({q_range})", q_mean_v), st_f4),
            ("n", entry["disc_pct"], st_in_pct),
            ("n", entry["rec_vat_pct"], st_in_pct),
            ("f", (net_f, entry["net_mean_cached"]), st_f4),
            _user_or_dash(entry["as_of"], st_ctr),
            _user_or_dash(_display_ref_url(entry["source_url"]), st_txt),
        ]
        ht = _calc_row_height([(entry["label"], 38.0), (_display_ref_url(entry["source_url"]), 42.0)], min_ht=22.5)
        s2.add_row(row_cells, row_idx=r, height=ht)
        s2_net_ref_by_key[entry["key"]] = (f"{s2_q}!{net_col_ltr}{r}", entry["net_mean_cached"])
        for alt_k in entry.get("alt_keys") or []:
            s2_net_ref_by_key[alt_k] = (f"{s2_q}!{net_col_ltr}{r}", entry["net_mean_cached"])

    _append_sheet_attribution_row(s2, is_rtl)

    # -------------------------------------------------------------------------
    # STEP B: Build Sheet 1 (Rate Build-Up / بطاقة بناء السعر)
    # -------------------------------------------------------------------------
    s1_widths = [11.0, 38.0, dyn_num_w, 15.0, 14.0, 14.0, 16.0, max(17.0, dyn_num_w - 1.0), 12.0, dyn_num_w, dyn_num_w, 36.0]
    s1 = _SheetBuilder(
        s1_title,
        col_widths=s1_widths,
        is_rtl=is_rtl,
        freeze_row=4,
        footer_text=sheet_footer,
        print_title_rows="$1:$4",
    )

    title_txt = (
        f"بطاقة بناء السعر الهندسي (CostAnatomy): {_loc_txt(proj['item_name'])}"
        if is_rtl
        else f"CostAnatomy · Engineering Rate Build-Up: {proj['item_name']}"
    )
    date_meta = (
        wrap_ltr_math(date_disp)
        if not re.search(r"[\u0600-\u06FF]", str(date_disp))
        else date_disp
    )
    meta_txt = (
        f"الجهة الطالبة: {_loc_txt(asker)} | الموقع: {_loc_txt(loc_disp)} | وحدة المقايسة: 1 {unit_disp} | العملة: {cur_disp} | التاريخ: {date_meta}"
        if is_rtl
        else f"Role: {asker} | Location: {loc_disp} | BOQ Unit: 1 {unit_disp} | Currency: {cur} | Date: {date_disp}"
    )
    if proj.get("specification_summary"):
        meta_txt += f" | {_loc_txt(proj['specification_summary'])}"

    s1.add_row([("us", title_txt, ST_BANNER)] + [("s", "", ST_BANNER)] * 11, height=34.0)
    s1.add_merge("A1:L1")
    meta_ht = _calc_row_height([(meta_txt, sum(s1_widths) * 0.92)], min_ht=26.0, line_ht=14.5, max_ht=64.0)
    s1.add_row([("us", meta_txt, ST_META)] + [("s", "", ST_META)] * 11, height=meta_ht)
    s1.add_merge("A2:L2")

    # Row 3: Color coding legend
    legend_txt = (
        "دليل الألوان القياسي: أزرق = مدخلات قابلة للتعديل | أخضر = ربط تلقائي من سجل استقصاء السوق | أسود = معادلات حسابية حية"
        if is_rtl
        else "Color Key: Blue = Editable Input | Green = Live Link from Market Price Survey | Black = Live Formula"
    )
    s1.add_row([("s", legend_txt, ST_LEGEND)] + [("s", "", ST_LEGEND)] * 11, height=22.0)
    s1.add_merge("A3:L3")

    # Row 4: Editable BOQ Quantity ($C$4), Engineering-to-BOQ Factor ($G$4), AACE Class & Verification Badge
    qty_lbl = "كمية البند بالمقايسة (قابلة للتعديل):" if is_rtl else "BOQ Quantity (Editable):"
    conv_lbl = (
        f"معامل تحويل ({eng_unit_disp} إلى {unit_disp}):"
        if is_rtl
        else f"Unit Factor ({eng_unit_disp} to {unit_disp}):"
    )
    conv_unit_cell = f"{eng_unit_disp} لكل {unit_disp}" if is_rtl else f"{eng_unit_disp}/{unit_disp}"
    vgate_top = result.get("verification_gate") or {}
    gate_ok_top = bool(vgate_top.get("strict_all_passed", vgate_top.get("passed", False)))
    aace_badge = f"AACE: {summ['aace_class']}"
    gate_badge = (
        ("بوابة التدقيق: مطابق" if gate_ok_top else "بوابة التدقيق: مراجعة")
        if is_rtl
        else ("Audit Gate: PASS" if gate_ok_top else "Audit Gate: REVIEW")
    )
    gate_st = ST_BADGE_PASS if gate_ok_top else ST_BADGE_WARN
    s1.add_row(
        [
            ("s", qty_lbl, ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("n", base_qty, ST_IN_HIGHLIGHT),
            ("us", unit_disp, ST_TXT_CENTER),
            ("s", conv_lbl, ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("n", eng_factor, ST_IN_HIGHLIGHT),
            ("us", conv_unit_cell, ST_TXT_CENTER),
            ("s", aace_badge, ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("s", gate_badge, gate_st),
            ("s", "", gate_st),
        ],
        height=27.0,
    )
    s1.add_merge("A4:B4")
    s1.add_merge("E4:F4")
    s1.add_merge("I4:J4")
    s1.add_merge("K4:L4")

    pillar_summary = result.get("pillar_summary") or []
    has_pillars = len(pillar_summary) > 0

    s1.add_row([], height=10.0)
    # Reserve rows for Executive Cost Summary (Columns A:E; Chart sits cleanly in Columns F:L when has_pillars)
    r_exec_sec = s1.add_row(
        [("s", "ملخص التكلفة المباشرة للبند" if is_rtl else "Executive Direct Cost Summary", ST_SECTION)]
        + [("s", "", ST_SECTION)] * (4 if has_pillars else 11),
        height=26.0,
    )
    s1.add_merge(f"A{r_exec_sec}:{'E' if has_pillars else 'L'}{r_exec_sec}")
    r_exec_th = s1.add_row(
        [
            ("s", "البيان" if is_rtl else "Cost Metric", ST_TH),
            ("s", "", ST_TH),
            ("s", "القيمة" if is_rtl else "Value", ST_TH),
            ("s", "الوحدة / ملاحظات" if is_rtl else "Unit / Basis", ST_TH),
            ("s", "", ST_TH),
        ],
        height=26.0,
    )
    s1.add_merge(f"A{r_exec_th}:B{r_exec_th}")
    s1.add_merge(f"D{r_exec_th}:E{r_exec_th}")

    r_sum_eng = s1.next_row()
    r_sum_net = s1.next_row()
    r_sum_tot_proj = s1.next_row()
    r_sum_margins = s1.next_row()
    r_sum_non_rec = s1.next_row()
    r_sum_rec = s1.next_row()
    r_sum_gross = s1.next_row()
    r_sum_low = s1.next_row()
    r_sum_high = s1.next_row()

    pillar_reserved_rows: list[tuple[int, dict[str, Any]]] = []
    pillar_cell_refs: dict[int, list[str]] = {p: [] for p in PILLAR_DEFS}
    if has_pillars:
        s1.add_row([], height=10.0)
        r_p_sec = s1.add_row(
            [("s", "توزيع التكلفة المباشرة حسب المحاور الهندسية الـ 6" if is_rtl else "6-Pillar Engineering Cost Breakdown", ST_SECTION)]
            + [("s", "", ST_SECTION)] * 4,
            height=26.0,
        )
        s1.add_merge(f"A{r_p_sec}:E{r_p_sec}")
        r_p_th = s1.add_row(
            [
                ("s", "المحور الهندسي" if is_rtl else "Engineering Pillar", ST_TH),
                ("s", "", ST_TH),
                ("s", f"تكلفة {eng_unit_disp}" if is_rtl else f"Cost/{eng_unit_disp}", ST_TH),
                ("s", f"تكلفة {unit_disp}" if is_rtl else f"Cost/{unit_disp}", ST_TH),
                ("s", "النسبة %" if is_rtl else "Share %", ST_TH),
            ],
            height=26.0,
        )
        s1.add_merge(f"A{r_p_th}:B{r_p_th}")
        for ps_item in pillar_summary:
            pillar_reserved_rows.append((s1.next_row(), ps_item))

    # Classify all components across stages into tailored QS tables
    mat_items: list[tuple[dict[str, Any], dict[str, Any]]] = []
    crew_items: list[tuple[dict[str, Any], dict[str, Any]]] = []
    burden_ot_items: list[tuple[dict[str, Any], dict[str, Any]]] = []
    equip_items: list[tuple[dict[str, Any], dict[str, Any]]] = []

    for st in result["stages"]:
        for comp in st["components"]:
            bu = comp.get("buildup")
            btype = bu.get("type") if isinstance(bu, dict) else None
            cat = comp["category"]
            if btype in ("worker_allowance", "overtime_shift"):
                burden_ot_items.append((st, comp))
            elif btype == "crew_productivity" or (btype is None and cat == "labor"):
                crew_items.append((st, comp))
            elif btype in ("equipment_productivity", "reuses", "freight_trip") or cat in ("equipment", "logistics", "subcontract", "other"):
                equip_items.append((st, comp))
            else:
                mat_items.append((st, comp))

    comp_cost_row_map: dict[str, int] = {}
    conf_cost_rows: list[int] = []
    emb_rec_comp_exprs: list[str] = []
    emb_non_rec_comp_exprs: list[str] = []

    def _register_pillar_cell(p_val: Any, st_obj: dict[str, Any], row_num: int) -> None:
        if not has_pillars:
            return
        pv = int(p_val or st_obj.get("pillar") or 6)
        if pv in pillar_cell_refs:
            pillar_cell_refs[pv].append(f"J{row_num}")

    def _fx_cell_for(ccur: str, fx_val: float, alt: bool = False) -> tuple[str, Any, int]:
        norm_c = ccur.strip().upper()
        if norm_c != cur and f"fx::{norm_c}" in s2_net_ref_by_key:
            ref_str, cached_fx = s2_net_ref_by_key[f"fx::{norm_c}"]
            return ("f", (ref_str, cached_fx), _z(alt, ST_LINK_DEC4, ST_LINK_DEC4_ALT))
        return ("n", fx_val, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT))

    def _track_embedded_input_vat_expr(comp: dict[str, Any], net_target_expr: str, stage_id: str) -> None:
        inc_t = float(comp.get("includes_tax_pct") or 0.0)
        if inc_t > 0.0:
            inc_repr = repr(inc_t)
            if comp.get("tax_recoverable", True) is not False:
                if (not has_cum_rec_tax_any) and (not stage_has_own_rec_tax_map.get(stage_id, False)):
                    emb_rec_comp_exprs.append(f"ROUND(({net_target_expr})*{inc_repr},{calc_dec})")
            else:
                emb_non_rec_comp_exprs.append(
                    f"ROUND(({net_target_expr})*({inc_repr}/(1+{inc_repr})),{calc_dec})"
                )

    def _track_embedded_input_vat(comp: dict[str, Any], g_ref: str, h_ref: str, i_ref: str, stage_id: str = "") -> None:
        _track_embedded_input_vat_expr(comp, f"{g_ref}*{h_ref}*{i_ref}", stage_id)

    def _comp_ref_note(comp: dict[str, Any]) -> str:
        lb = comp.get("loss_breakdown")
        lb_txt = ""
        if isinstance(lb, list) and lb:
            parts = [
                f"{round(float(x.get('pct', 0.0)) * 100.0, 2):g}% {_loc_txt(x.get('reason') or '')}".strip()
                for x in lb
                if isinstance(x, dict) and float(x.get("pct", 0.0)) > 0
            ]
            if parts:
                lb_txt = ("هالك: " if is_rtl else "Waste: ") + " + ".join(parts)
        src = _display_ref_url(comp.get("source_url")) if comp.get("source_url") else (_loc_txt(comp.get("notes")) or "-")
        return f"{lb_txt} | {src}" if lb_txt else src

    # -------------------------------------------------------------------------
    # TABLE A: Materials, Raw Inputs & Consumables
    # -------------------------------------------------------------------------
    if mat_items:
        s1.add_row([], height=10.0)
        r_sa = s1.add_row(
            [
                (
                    "s",
                    "أولاً: المواد والخامات وإكسسوارات البند (بناء الكميات الصافية والهالك الفيزيائي)"
                    if is_rtl
                    else "A. Materials, Raw Inputs & Trade Accessories",
                    ST_SECTION,
                )
            ]
            + [("s", "", ST_SECTION)] * 11,
            height=26.0,
        )
        s1.add_merge(f"A{r_sa}:L{r_sa}")
        th_a = (
            [
                "المرحلة",
                "الخامة / المادة",
                "الوحدة",
                "الكمية الصافية",
                "معامل التحويل",
                "معامل الهالك",
                f"الكمية الإجمالية لكل {unit_disp}",
                "متوسط السعر الصافي",
                "سعر الصرف",
                f"التكلفة ({boq_rate_disp})",
                "مستوى الثقة",
                "مرجع التسعير وتفكيك الهالك",
            ]
            if is_rtl
            else [
                "Stage #",
                "Material / Input",
                "Unit",
                "Net Qty",
                "Conv. Mult",
                "Waste Mult",
                f"Gross Qty/{unit_disp}",
                "Net Mean Price",
                "FX Rate",
                f"Unit Cost ({boq_rate_disp})",
                "Confidence",
                "Source & Physical Waste Basis",
            ]
        )
        s1.add_row([("s", h, ST_TH) for h in th_a], height=28.0)

        for row_i, (st, comp) in enumerate(mat_items):
            r = s1.next_row()
            alt = (row_i % 2 == 1)
            cid = comp["id"]
            cost_basis = comp.get("cost_basis") or "per_unit"
            basis_unit = comp.get("basis_unit") or "boq"
            s2_ref, s2_cached = s2_net_ref_by_key[f"comp::{cid}"]

            if cost_basis == "lump_sum_amortized":
                d_val = float(comp["raw_quantity_input"])
                g_formula = f"IF($C$4>0,(D{r}/$C$4)*E{r}*F{r},0)"
            elif basis_unit == "engineering":
                d_val = float(comp["eng_raw_quantity_input"])
                g_formula = f"D{r}*E{r}*F{r}*$G$4"
            else:
                d_val = float(comp["raw_quantity_input"])
                g_formula = f"D{r}*E{r}*F{r}"

            g_cached = float(comp["gross_qty_per_unit"])
            j_cached = float(comp["cost_target"])
            _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}", st["id"])
            cname = _loc_txt(comp["name"])
            note_txt = _comp_ref_note(comp)
            ht = _calc_row_height([(cname, 38.0), (note_txt, 36.0)], min_ht=22.5)

            s1.add_row(
                [
                    ("n", st["order"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                    ("us", cname, _z(alt, ST_TXT, ST_TXT_ALT)),
                    _user_or_dash(format_unit_label(comp["unit"], is_rtl), _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                    ("n", d_val, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                    ("n", float(comp["conversion_multiplier"]), _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                    ("n", float(comp["loss_multiplier"]), _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                    ("f", (g_formula, g_cached), _z(alt, ST_F_DEC4, ST_F_DEC4_ALT)),
                    ("f", (s2_ref, s2_cached), _z(alt, ST_LINK_DEC4, ST_LINK_DEC4_ALT)),
                    _fx_cell_for(comp["currency"], float(comp["fx_rate"]), alt=alt),
                    ("f", (f"ROUND(G{r}*H{r}*I{r},{calc_dec})", j_cached), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                    ("us", comp["confidence"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                    _user_or_dash(note_txt, _z(alt, ST_TXT, ST_TXT_ALT)),
                ],
                row_idx=r,
                height=ht,
            )
            comp_cost_row_map[cid] = r
            conf_cost_rows.append(r)
            _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE B: Labor Crews, Daily Wages, Site Hours & Productivity
    # -------------------------------------------------------------------------
    if crew_items:
        s1.add_row([], height=10.0)
        r_sb = s1.add_row(
            [
                (
                    "s",
                    "ثانياً: طواقم العمالة وساعات الإنتاج الصافية بالموقع ومعدلات الإنتاجية"
                    if is_rtl
                    else "B. Labor Crews, Daily Wages, Net Site Hours & Productivity",
                    ST_SECTION,
                )
            ]
            + [("s", "", ST_SECTION)] * 11,
            height=26.0,
        )
        s1.add_merge(f"A{r_sb}:L{r_sb}")
        th_b = (
            [
                "المرحلة",
                "الطاقم / المهنة",
                "الوحدة",
                "العدد / ساعات مدفوعة",
                "معامل الموقع / ساعات صافية",
                "الإنتاجية اليومية",
                "تكلفة اليومية / الإجمالي",
                "الأجر / تكلفة الوحدة",
                "سعر الصرف",
                f"التكلفة ({boq_rate_disp})",
                "مستوى الثقة",
                "مرجع الأجور والإنتاجية",
            ]
            if is_rtl
            else [
                "Stage #",
                "Crew / Trade Role",
                "Unit",
                "Count / Paid Hrs",
                "Site Mult / Net Hrs",
                "Daily Output",
                "Daily Crew Cost / Gross",
                "Daily Wage / Unit Rate",
                "FX Rate",
                f"Unit Cost ({boq_rate_disp})",
                "Confidence",
                "Wage & Output Reference",
            ]
        )
        s1.add_row([("s", h, ST_TH) for h in th_b], height=28.0)

        for st, comp in crew_items:
            cid = comp["id"]
            bu = comp.get("buildup")
            if isinstance(bu, dict) and bu.get("type") == "crew_productivity":
                disc_c = float(comp.get("commercial_discount_pct") or 0.0)
                inc_tc = float(comp.get("includes_tax_pct") or 0.0)
                rec_sc = inc_tc if comp.get("tax_recoverable", True) is not False else 0.0
                has_net_adj = (disc_c > 0.0) or (rec_sc > 0.0)
                member_rows: list[int] = []
                for m_idx, m in enumerate(bu["crew"]):
                    rm = s1.next_row()
                    alt = (m_idx % 2 == 1)
                    member_rows.append(rm)
                    m_ref, m_cached = s2_net_ref_by_key[f"crew::{cid}::{m_idx}"]
                    cnt_v = float(m["count"])
                    line_daily_v = cnt_v * m_cached
                    g_mem_f = f"D{rm}*H{rm}"
                    role_lbl = f"  \u2022 {_loc_txt(m['role'])}"
                    src_m = _display_ref_url(m.get("source_url") or comp.get("source_url"))
                    s1.add_row(
                        [
                            ("n", st["order"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                            ("us", role_lbl, _z(alt, ST_TXT, ST_TXT_ALT)),
                            ("s", "فرد لكل يوم" if is_rtl else "person-day", _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                            ("n", cnt_v, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                            ("s", "", _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                            ("s", "", _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                            ("f", (g_mem_f, line_daily_v), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                            ("f", (m_ref, m_cached), _z(alt, ST_LINK_DEC2, ST_LINK_DEC2_ALT)),
                            ("s", "", _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                            ("s", "", _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                            ("s", "CREW_MEMBER", _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                            _user_or_dash(src_m, _z(alt, ST_TXT, ST_TXT_ALT)),
                        ],
                        row_idx=rm,
                        height=_calc_row_height([(role_lbl, 38.0), (src_m, 36.0)], min_ht=22.0),
                    )

                sh_meta = bu.get("site_hours")
                r_sh: int | None = None
                conv_loss_m = float(comp["conversion_multiplier"]) * float(comp["loss_multiplier"])
                sf_exact = float(bu.get("site_factor_exact", bu["site_factor"]))
                sf_explicit = bool(bu.get("site_factor_explicit", False))
                site_mult = sf_exact * conv_loss_m
                if isinstance(sh_meta, dict):
                    r_sh = s1.next_row()
                    paid_hv = float(sh_meta.get("paid_shift_hours", 8.0))
                    net_hv = float(sh_meta.get("net_productive_hours", 8.0))
                    sh_lbl = (
                        "  \u2022 ساعات الوردية المدفوعة مقابل ساعات الإنتاج الصافية بالموقع"
                        if is_rtl
                        else "  \u2022 Paid Shift Hours vs. Net Productive Site Hours"
                    )
                    sh_rsn = _loc_txt(sh_meta.get("loss_reason") or "-")
                    s1.add_row(
                        [
                            ("n", st["order"], ST_TXT_CENTER),
                            ("us", sh_lbl, ST_TXT),
                            ("s", "ساعة" if is_rtl else "hr", ST_TXT_CENTER),
                            ("n", paid_hv, ST_IN_DEC4),
                            ("n", net_hv, ST_IN_DEC4),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "SITE_HOURS", ST_TXT_CENTER),
                            _user_or_dash(sh_rsn, ST_TXT),
                        ],
                        row_idx=r_sh,
                        height=_calc_row_height([(sh_lbl, 38.0), (sh_rsn, 36.0)], min_ht=22.5),
                    )

                r = s1.next_row()
                rm_first, rm_last = member_rows[0], member_rows[-1]
                d_out = float(bu["daily_output"])
                crew_daily_cached = float(comp["unit_cost_native"])
                scale_expr = "*$G$4" if (comp.get("basis_unit") == "engineering") else ""
                scale_val = eng_factor if (comp.get("basis_unit") == "engineering") else 1.0
                if r_sh is not None and not sf_explicit:
                    e_cell: tuple[str, Any, int] = (
                        "f",
                        (f"IF(E{r_sh}>0,ROUND(D{r_sh}/E{r_sh},12),0)", sf_exact),
                        ST_F_DEC4,
                    )
                else:
                    e_cell = ("n", sf_exact, ST_IN_DEC4)

                g_crew_f = f"SUM(G{rm_first}:G{rm_last})" if has_net_adj else f"ROUND(SUM(G{rm_first}:G{rm_last}),4)"
                cl_expr = "" if abs(conv_loss_m - 1.0) < 1e-12 else f"*{repr(conv_loss_m)}"
                if comp.get("cost_basis") == "lump_sum_amortized":
                    h_formula = f"IF(AND($C$4>0,F{r}>0),(G{r}*ROUND(E{r}/F{r},12){cl_expr})/$C$4,0)"
                    h_cached = (crew_daily_cached * round(sf_exact / d_out, 12) * conv_loss_m) / base_qty
                else:
                    h_formula = f"IF(F{r}>0,(G{r}*ROUND(E{r}/F{r},12){cl_expr}){scale_expr},0)"
                    h_cached = (crew_daily_cached * round(sf_exact / d_out, 12) * conv_loss_m) * scale_val

                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat_expr(comp, f"H{r}*I{r}", st["id"])
                prod_ref = _loc_txt(bu.get("productivity_source")) or _display_ref_url(bu.get("productivity_source_url") or comp.get("source_url"))
                out_u_lbl = format_unit_label(bu["output_unit"], is_rtl)
                prod_unit_cell = f"{out_u_lbl} لكل يوم" if is_rtl else f"{out_u_lbl}/day"
                cname = _loc_txt(comp["name"])
                s1.add_row(
                    [
                        ("n", st["order"], ST_SUB_LBL),
                        ("us", cname, ST_SUB_LBL),
                        ("us", prod_unit_cell, ST_SUB_LBL),
                        ("f", (f"SUM(D{rm_first}:D{rm_last})", sum(float(x["count"]) for x in bu["crew"])), ST_F_DEC4),
                        e_cell,
                        ("n", d_out, ST_IN_DEC4),
                        ("f", (g_crew_f, crew_daily_cached), ST_SUB_DEC2),
                        ("f", (h_formula, h_cached), ST_F_DEC4),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(H{r}*I{r},{calc_dec})", j_cached), ST_SUB_DEC2),
                        ("us", comp["confidence"], ST_SUB_LBL),
                        _user_or_dash(prod_ref, ST_SUB_LBL),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (prod_ref, 36.0)], min_ht=24.0),
                )
                comp_cost_row_map[cid] = r
                conf_cost_rows.append(r)
                _register_pillar_cell(comp.get("pillar"), st, r)
            else:
                r = s1.next_row()
                cost_basis = comp.get("cost_basis") or "per_unit"
                basis_unit = comp.get("basis_unit") or "boq"
                s2_ref, s2_cached = s2_net_ref_by_key[f"comp::{cid}"]
                if cost_basis == "lump_sum_amortized":
                    d_val = float(comp["raw_quantity_input"])
                    g_formula = f"IF($C$4>0,(D{r}/$C$4)*E{r}*F{r},0)"
                elif basis_unit == "engineering":
                    d_val = float(comp["eng_raw_quantity_input"])
                    g_formula = f"D{r}*E{r}*F{r}*$G$4"
                else:
                    d_val = float(comp["raw_quantity_input"])
                    g_formula = f"D{r}*E{r}*F{r}"
                g_cached = float(comp["gross_qty_per_unit"])
                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}", st["id"])
                cname = _loc_txt(comp["name"])
                note_txt = _comp_ref_note(comp)
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", cname, ST_TXT),
                        _user_or_dash(format_unit_label(comp["unit"], is_rtl), ST_TXT_CENTER),
                        ("n", d_val, ST_IN_DEC4),
                        ("n", float(comp["conversion_multiplier"]), ST_IN_DEC4),
                        ("n", float(comp["loss_multiplier"]), ST_IN_DEC4),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC4),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(G{r}*H{r}*I{r},{calc_dec})", j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        _user_or_dash(note_txt, ST_TXT),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (note_txt, 36.0)], min_ht=22.5),
                )
                comp_cost_row_map[cid] = r
                conf_cost_rows.append(r)
                _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE B2: Worker Housing, Transport, Subsistence, PPE & Overtime Shifts
    # -------------------------------------------------------------------------
    if burden_ot_items:
        s1.add_row([], height=10.0)
        r_sb2 = s1.add_row(
            [
                (
                    "s",
                    "ثانياً (ب): الإعاشة والسكن والمواصلات ومهمات السلامة والسهرات (قابلة للتعديل أو التصفير)"
                    if is_rtl
                    else "B2. Crew Housing, Shuttle, Subsistence, PPE & Overtime Build-Up (Editable / Zeroable)",
                    ST_SECTION,
                )
            ]
            + [("s", "", ST_SECTION)] * 11,
            height=26.0,
        )
        s1.add_merge(f"A{r_sb2}:L{r_sb2}")
        th_b2 = (
            [
                "المرحلة",
                "بند الإعاشة / السهرة",
                "وحدة الفترة",
                "مرافق إضافية / نسبة السهرة",
                "عدد الأفراد / تكلفة السهرة",
                "أيام الفترة / الإنتاجية",
                "عمالة محملة (فرد.يوم) / معامل",
                "السعر الأساسي / أجر الطاقم",
                "سعر الصرف",
                f"التكلفة ({boq_rate_disp})",
                "مستوى الثقة",
                "الأساس الهندسي والمصدر",
            ]
            if is_rtl
            else [
                "Stage #",
                "Allowance / Overtime Item",
                "Period Unit",
                "Extras / Night Share",
                "Workers / Shift OT Cost",
                "Days / Daily Output",
                "Paid Man-Days / Qty",
                "Base Period Cost / Crew Wage",
                "FX Rate",
                f"Unit Cost ({boq_rate_disp})",
                "Confidence",
                "Engineering Basis & Source",
            ]
        )
        s1.add_row([("s", h, ST_TH) for h in th_b2], height=28.0)

        for row_i, (st, comp) in enumerate(burden_ot_items):
            alt = (row_i % 2 == 1)
            cid = comp["id"]
            bu = comp["buildup"]
            btype = bu["type"]
            disc_c = float(comp.get("commercial_discount_pct") or 0.0)
            inc_tc = float(comp.get("includes_tax_pct") or 0.0)
            rec_sc = inc_tc if comp.get("tax_recoverable", True) is not False else 0.0
            net_mult_c = (1.0 - disc_c) / (1.0 + rec_sc)
            cl_mult = float(comp["conversion_multiplier"]) * float(comp["loss_multiplier"])
            cost_basis = comp.get("cost_basis") or "per_unit"
            basis_unit = comp.get("basis_unit") or "boq"
            cname = _loc_txt(comp["name"])
            src_c = _display_ref_url(comp.get("source_url"))

            if btype == "worker_allowance":
                r = s1.next_row()
                s2_ref, s2_cached = s2_net_ref_by_key[f"allow::{cid}"]
                extra_v = float(bu["extra_period_cost"])
                ws_v = float(bu["workers_shared"])
                dp_v = float(bu["days_per_period"])
                pmd_v = float(bu.get("paid_man_days_exact", bu["paid_man_days"]))
                if cost_basis == "lump_sum_amortized":
                    gross_expr = f"IF(AND($C$4>0,(E{r}*F{r})>0),(ROUND(G{r}/(E{r}*F{r}),12)/$C$4)*{repr(cl_mult)},0)"
                elif basis_unit == "engineering":
                    gross_expr = f"IF((E{r}*F{r})>0,ROUND(G{r}/(E{r}*F{r}),12)*$G$4*{repr(cl_mult)},0)"
                else:
                    gross_expr = f"IF((E{r}*F{r})>0,ROUND(G{r}/(E{r}*F{r}),12)*{repr(cl_mult)},0)"
                rate_expr = (
                    f"ROUND(H{r}+D{r},4)"
                    if abs(net_mult_c - 1.0) < 1e-12
                    else f"(H{r}+(D{r}*{repr(net_mult_c)}))"
                )
                net_unrounded_expr = f"({gross_expr})*{rate_expr}*I{r}"
                j_formula = f"ROUND({net_unrounded_expr},{calc_dec})"
                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat_expr(comp, net_unrounded_expr, st["id"])
                s1.add_row(
                    [
                        ("n", st["order"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("us", cname, _z(alt, ST_TXT, ST_TXT_ALT)),
                        _user_or_dash(format_unit_label(bu.get("period_unit") or comp["unit"], is_rtl), _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("n", extra_v, _z(alt, ST_IN_DEC2, ST_IN_DEC2_ALT)),
                        ("n", ws_v, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", dp_v, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", pmd_v, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("f", (s2_ref, s2_cached), _z(alt, ST_LINK_DEC2, ST_LINK_DEC2_ALT)),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"]), alt=alt),
                        ("f", (j_formula, j_cached), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                        ("us", comp["confidence"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        _user_or_dash(src_c, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (src_c, 36.0)], min_ht=22.5),
                )
                comp_cost_row_map[cid] = r
                conf_cost_rows.append(r)
                _register_pillar_cell(comp.get("pillar"), st, r)
            else:
                r_ot1 = s1.next_row()
                ot_param_lbl = (
                    "  \u2022 محددات السهرة (ساعات الوردية / ساعات السهرة / المعامل / أفراد السهرة / وجبة الفرد)"
                    if is_rtl
                    else "  \u2022 Overtime Params (Std Hrs / OT Hrs / Mult / Headcount / Meal Cost)"
                )
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", ot_param_lbl, ST_TXT),
                        ("s", "ساعة / وجبة" if is_rtl else "hr / meal", ST_TXT_CENTER),
                        ("n", float(bu["standard_shift_hours"]), ST_IN_DEC4),
                        ("n", float(bu["overtime_hours"]), ST_IN_DEC4),
                        ("n", float(bu["overtime_multiplier"]), ST_IN_DEC4),
                        ("n", float(bu["crew_headcount"]), ST_IN_DEC4),
                        ("n", float(bu["evening_meal_per_worker"]), ST_IN_DEC2),
                        ("s", "", ST_TXT_CENTER),
                        ("s", "", ST_TXT_CENTER),
                        ("s", "OT_PARAMS", ST_TXT_CENTER),
                        _user_or_dash(src_c, ST_TXT),
                    ],
                    row_idx=r_ot1,
                    height=_calc_row_height([(ot_param_lbl, 38.0), (src_c, 36.0)], min_ht=22.5),
                )

                r = s1.next_row()
                s2_ref, s2_cached = s2_net_ref_by_key[f"ot::{cid}"]
                occ_v = float(bu["occurrence_share"])
                d_out = float(bu["daily_output"])
                e_cached = float(comp["unit_cost_native"])
                g_cached = float(comp["gross_qty_per_unit"])
                j_cached = float(comp["cost_target"])
                meal_mult_expr = "" if abs(net_mult_c - 1.0) < 1e-12 else f"*{repr(net_mult_c)}"
                if abs(net_mult_c - 1.0) < 1e-12:
                    e_formula = f"IF(D{r_ot1}>0,ROUND(D{r}*(((H{r}/D{r_ot1})*E{r_ot1}*F{r_ot1})+(G{r_ot1}*H{r_ot1})),4),0)"
                else:
                    e_formula = f"IF(D{r_ot1}>0,D{r}*(((H{r}/D{r_ot1})*E{r_ot1}*F{r_ot1})+(G{r_ot1}*H{r_ot1}{meal_mult_expr})),0)"
                if cost_basis == "lump_sum_amortized":
                    g_formula = f"IF(AND($C$4>0,F{r}>0),(ROUND(1/F{r},12)/$C$4)*{repr(cl_mult)},0)"
                elif basis_unit == "engineering":
                    g_formula = f"IF(F{r}>0,ROUND(1/F{r},12)*$G$4*{repr(cl_mult)},0)"
                else:
                    g_formula = f"IF(F{r}>0,ROUND(1/F{r},12)*{repr(cl_mult)},0)"
                _track_embedded_input_vat_expr(comp, f"G{r}*E{r}*I{r}", st["id"])
                out_u_lbl = format_unit_label(bu["output_unit"], is_rtl)
                prod_unit_cell = f"{out_u_lbl} لكل يوم" if is_rtl else f"{out_u_lbl}/day"
                s1.add_row(
                    [
                        ("n", st["order"], ST_SUB_LBL),
                        ("us", cname, ST_SUB_LBL),
                        ("us", prod_unit_cell, ST_SUB_LBL),
                        ("n", occ_v, ST_IN_PCT),
                        ("f", (e_formula, e_cached), ST_SUB_DEC2),
                        ("n", d_out, ST_IN_DEC4),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC2),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(G{r}*E{r}*I{r},{calc_dec})", j_cached), ST_SUB_DEC2),
                        ("us", comp["confidence"], ST_SUB_LBL),
                        _user_or_dash(src_c, ST_SUB_LBL),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (src_c, 36.0)], min_ht=24.0),
                )
                comp_cost_row_map[cid] = r
                conf_cost_rows.append(r)
                _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE C: Equipment, Formwork Reuses, Freight Trips & QC
    # -------------------------------------------------------------------------
    if equip_items:
        s1.add_row([], height=10.0)
        r_sc = s1.add_row(
            [
                (
                    "s",
                    "ثالثاً: المعدات والشدات (مرات الاستخدام) ونولون النقل والتعتيق واختبارات المعمل"
                    if is_rtl
                    else "C. Equipment, Formwork Reuses, Freight Trips & Lab QC",
                    ST_SECTION,
                )
            ]
            + [("s", "", ST_SECTION)] * 11,
            height=26.0,
        )
        s1.add_merge(f"A{r_sc}:L{r_sc}")
        th_c = (
            [
                "المرحلة",
                "المعدة / الشدة / النقل",
                "الوحدة",
                "الكمية / العدد",
                "مرات الاستخدام / الحمولة / الوقود",
                "الإنتاجية / التعتيق / الهالك",
                f"المعدل المحمل لكل {unit_disp}",
                "السعر / نولون النقلة / الإيجار",
                "سعر الصرف",
                f"التكلفة ({boq_rate_disp})",
                "مستوى الثقة",
                "الأساس الهندسي والمصدر",
            ]
            if is_rtl
            else [
                "Stage #",
                "Plant / Formwork / Freight",
                "Unit",
                "Count / Mat Qty",
                "Reuses / Payload / Fuel+Op",
                "Output / Unload / Waste",
                f"Amortized Qty/{unit_disp}",
                "Net Rate / Trip / Rental",
                "FX Rate",
                f"Unit Cost ({boq_rate_disp})",
                "Confidence",
                "Basis & Source",
            ]
        )
        s1.add_row([("s", h, ST_TH) for h in th_c], height=28.0)

        for row_i, (st, comp) in enumerate(equip_items):
            r = s1.next_row()
            alt = (row_i % 2 == 1)
            cid = comp["id"]
            bu = comp.get("buildup")
            btype = bu.get("type") if isinstance(bu, dict) else None
            cname = _loc_txt(comp["name"])

            if btype == "equipment_productivity" and isinstance(bu, dict):
                s2_ref, s2_cached = s2_net_ref_by_key[f"equip::{cid}"]
                eq_cnt = float(bu["equipment_count"])
                fuel_op = float(bu["daily_fuel_cost"]) + float(bu["daily_operator_cost"])
                d_out = float(bu["daily_output"])
                disc_c = float(comp.get("commercial_discount_pct") or 0.0)
                inc_tc = float(comp.get("includes_tax_pct") or 0.0)
                rec_sc = inc_tc if comp.get("tax_recoverable", True) is not False else 0.0
                net_mult_c = (1.0 - disc_c) / (1.0 + rec_sc)
                sf_eq_exact = float(bu.get("site_factor_exact", bu["site_factor"]))
                cl_mult = float(comp["conversion_multiplier"]) * float(comp["loss_multiplier"])
                cl_expr = "" if abs(cl_mult - 1.0) < 1e-12 else f"*{repr(cl_mult)}"
                cost_basis = comp.get("cost_basis") or "per_unit"
                scale_expr = "*$G$4" if (comp.get("basis_unit") == "engineering") else ""
                g_cached = float(comp["gross_qty_per_unit"])
                if cost_basis == "lump_sum_amortized":
                    g_formula = f"IF(AND($C$4>0,F{r}>0),(ROUND({repr(sf_eq_exact)}/F{r},12)/$C$4){cl_expr},0)"
                else:
                    g_formula = f"IF(F{r}>0,ROUND({repr(sf_eq_exact)}/F{r},12){scale_expr}{cl_expr},0)"
                if abs(net_mult_c - 1.0) < 1e-12:
                    daily_expr = f"ROUND(D{r}*(H{r}+E{r}),4)"
                else:
                    daily_expr = f"(D{r}*(H{r}+(E{r}*{repr(net_mult_c)})))"
                net_unrounded_eq = f"G{r}*{daily_expr}*I{r}"
                j_formula = f"ROUND({net_unrounded_eq},{calc_dec})"
                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat_expr(comp, net_unrounded_eq, st["id"])
                out_u_lbl = format_unit_label(bu["output_unit"], is_rtl)
                prod_unit_cell = f"{out_u_lbl} لكل يوم" if is_rtl else f"{out_u_lbl}/day"
                src_eq = _display_ref_url(comp.get("source_url"))
                s1.add_row(
                    [
                        ("n", st["order"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("us", cname, _z(alt, ST_TXT, ST_TXT_ALT)),
                        ("us", prod_unit_cell, _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("n", eq_cnt, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", fuel_op, _z(alt, ST_IN_DEC2, ST_IN_DEC2_ALT)),
                        ("n", d_out, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("f", (g_formula, g_cached), _z(alt, ST_F_DEC4, ST_F_DEC4_ALT)),
                        ("f", (s2_ref, s2_cached), _z(alt, ST_LINK_DEC2, ST_LINK_DEC2_ALT)),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"]), alt=alt),
                        ("f", (j_formula, j_cached), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                        ("us", comp["confidence"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        _user_or_dash(src_eq, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (src_eq, 36.0)], min_ht=22.5),
                )
            elif btype == "freight_trip" and isinstance(bu, dict):
                s2_ref, s2_cached = s2_net_ref_by_key[f"freight::{cid}"]
                mat_qf = float(bu["material_qty_per_output"])
                cap_f = float(bu["payload_capacity"])
                unload_f = float(bu["unloading_cost_per_trip"])
                cl_mult = float(comp["conversion_multiplier"]) * float(comp["loss_multiplier"])
                disc_c = float(comp.get("commercial_discount_pct") or 0.0)
                inc_tc = float(comp.get("includes_tax_pct") or 0.0)
                rec_sc = inc_tc if comp.get("tax_recoverable", True) is not False else 0.0
                net_mult_c = (1.0 - disc_c) / (1.0 + rec_sc)
                cost_basis = comp.get("cost_basis") or "per_unit"
                basis_unit = comp.get("basis_unit") or "boq"
                if cost_basis == "lump_sum_amortized":
                    g_formula = f"IF(AND($C$4>0,E{r}>0),(ROUND(D{r}/E{r},12)/$C$4)*{repr(cl_mult)},0)"
                elif basis_unit == "engineering":
                    g_formula = f"IF(E{r}>0,ROUND(D{r}/E{r},12)*$G$4*{repr(cl_mult)},0)"
                else:
                    g_formula = f"IF(E{r}>0,ROUND(D{r}/E{r},12)*{repr(cl_mult)},0)"
                g_cached = float(comp["gross_qty_per_unit"])
                rate_expr = (
                    f"ROUND(H{r}+F{r},4)"
                    if abs(net_mult_c - 1.0) < 1e-12
                    else f"(H{r}+(F{r}*{repr(net_mult_c)}))"
                )
                net_unrounded_fr = f"G{r}*{rate_expr}*I{r}"
                j_formula = f"ROUND({net_unrounded_fr},{calc_dec})"
                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat_expr(comp, net_unrounded_fr, st["id"])
                p_u_lbl = format_unit_label(bu.get("payload_unit") or comp["unit"], is_rtl)
                trip_u_lbl = f"{p_u_lbl} لكل نقلة" if is_rtl else f"{p_u_lbl}/trip"
                note_txt = _comp_ref_note(comp)
                s1.add_row(
                    [
                        ("n", st["order"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("us", cname, _z(alt, ST_TXT, ST_TXT_ALT)),
                        ("us", trip_u_lbl, _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("n", mat_qf, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", cap_f, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", unload_f, _z(alt, ST_IN_DEC2, ST_IN_DEC2_ALT)),
                        ("f", (g_formula, g_cached), _z(alt, ST_F_DEC4, ST_F_DEC4_ALT)),
                        ("f", (s2_ref, s2_cached), _z(alt, ST_LINK_DEC2, ST_LINK_DEC2_ALT)),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"]), alt=alt),
                        ("f", (j_formula, j_cached), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                        ("us", comp["confidence"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        _user_or_dash(note_txt, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (note_txt, 36.0)], min_ht=22.5),
                )
            elif btype == "reuses" and isinstance(bu, dict):
                s2_ref, s2_cached = s2_net_ref_by_key[f"comp::{cid}"]
                mat_q = float(bu["material_qty_per_use"])
                reuses_n = float(bu["reuses_count"])
                conv_m = float(comp["conversion_multiplier"])
                loss_m = float(comp["loss_multiplier"])
                cost_basis = comp.get("cost_basis") or "per_unit"
                scale_expr = "*$G$4" if (comp.get("basis_unit") == "engineering") else ""
                if cost_basis == "lump_sum_amortized":
                    g_formula = f"IF(AND($C$4>0,E{r}>0),(ROUND(D{r}/E{r},12)/$C$4)*{repr(conv_m)}*F{r},0)"
                else:
                    g_formula = f"IF(E{r}>0,ROUND(D{r}/E{r},12)*{repr(conv_m)}*F{r}{scale_expr},0)"
                g_cached = float(comp["gross_qty_per_unit"])
                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}", st["id"])
                note_txt = _comp_ref_note(comp)
                s1.add_row(
                    [
                        ("n", st["order"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("us", cname, _z(alt, ST_TXT, ST_TXT_ALT)),
                        _user_or_dash(format_unit_label(comp["unit"], is_rtl), _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("n", mat_q, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", reuses_n, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", loss_m, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("f", (g_formula, g_cached), _z(alt, ST_F_DEC4, ST_F_DEC4_ALT)),
                        ("f", (s2_ref, s2_cached), _z(alt, ST_LINK_DEC4, ST_LINK_DEC4_ALT)),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"]), alt=alt),
                        ("f", (f"ROUND(G{r}*H{r}*I{r},{calc_dec})", j_cached), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                        ("us", comp["confidence"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        _user_or_dash(note_txt, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (note_txt, 36.0)], min_ht=22.5),
                )
            else:
                cost_basis = comp.get("cost_basis") or "per_unit"
                basis_unit = comp.get("basis_unit") or "boq"
                s2_ref, s2_cached = s2_net_ref_by_key[f"comp::{cid}"]
                if cost_basis == "lump_sum_amortized":
                    d_val = float(comp["raw_quantity_input"])
                    g_formula = f"IF($C$4>0,(D{r}/$C$4)*E{r}*F{r},0)"
                elif basis_unit == "engineering":
                    d_val = float(comp["eng_raw_quantity_input"])
                    g_formula = f"D{r}*E{r}*F{r}*$G$4"
                else:
                    d_val = float(comp["raw_quantity_input"])
                    g_formula = f"D{r}*E{r}*F{r}"
                g_cached = float(comp["gross_qty_per_unit"])
                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}", st["id"])
                note_txt = _comp_ref_note(comp)
                s1.add_row(
                    [
                        ("n", st["order"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("us", cname, _z(alt, ST_TXT, ST_TXT_ALT)),
                        _user_or_dash(format_unit_label(comp["unit"], is_rtl), _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        ("n", d_val, _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", float(comp["conversion_multiplier"]), _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("n", float(comp["loss_multiplier"]), _z(alt, ST_IN_DEC4, ST_IN_DEC4_ALT)),
                        ("f", (g_formula, g_cached), _z(alt, ST_F_DEC4, ST_F_DEC4_ALT)),
                        ("f", (s2_ref, s2_cached), _z(alt, ST_LINK_DEC4, ST_LINK_DEC4_ALT)),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"]), alt=alt),
                        ("f", (f"ROUND(G{r}*H{r}*I{r},{calc_dec})", j_cached), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                        ("us", comp["confidence"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                        _user_or_dash(note_txt, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(cname, 38.0), (note_txt, 36.0)], min_ht=22.5),
                )

            comp_cost_row_map[cid] = r
            conf_cost_rows.append(r)
            _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE D: Stage Waterfall, Upstream Markups & Statutory Taxes
    # -------------------------------------------------------------------------
    s1.add_row([], height=10.0)
    r_sd = s1.add_row(
        [
            (
                "s",
                "رابعاً: تسلسل المراحل وهوامش الموردين ومقاولي الباطن والضرائب"
                if is_rtl
                else "D. Stage Waterfall, Upstream Markups & Taxes",
                ST_SECTION,
            )
        ]
        + [("s", "", ST_SECTION)] * 11,
        height=26.0,
    )
    s1.add_merge(f"A{r_sd}:L{r_sd}")
    th_d = (
        [
            "رقم المرحلة",
            "المرحلة",
            "نوع السطر",
            "الجهة المنفذة",
            "أساس الاحتساب",
            "النسبة",
            "",
            "",
            "النسبة من البند",
            f"التكلفة ({boq_rate_disp})",
            "التراكمي / الثقة",
            "المرجع",
        ]
        if is_rtl
        else [
            "Stage #",
            "Stage",
            "Line Kind",
            "Actor",
            "Basis",
            "Rate %",
            "",
            "",
            "Share %",
            f"Cost ({cur}/{unit})",
            "Cumulative / Tier",
            "Reference",
        ]
    )
    r_th_d = s1.add_row([("s", h, ST_TH) for h in th_d], height=28.0)
    wf_first_r = r_th_d + 1

    stage_subtotal_rows: list[int] = []
    stage_margin_rows: list[int] = []
    stage_adder_row_map: dict[str, list[int]] = {}
    stage_margin_row_map: dict[str, int] = {}
    lump_sum_row_refs: list[str] = []
    for st in result["stages"]:
        for c in st["components"]:
            if (
                c.get("cost_basis") == "lump_sum_amortized"
                and c["id"] in comp_cost_row_map
                and (
                    float(c.get("cost_target", 0.0)) > 0.0
                    or (float(c.get("raw_quantity_input", 0.0)) > 0.0 and float(c.get("unit_cost_native", 0.0)) > 0.0)
                )
            ):
                lump_sum_row_refs.append(f"J{comp_cost_row_map[c['id']]}")
    stage_non_rec_tax_rows: list[int] = []
    stage_non_rec_tax_map: dict[str, list[tuple[int, str]]] = {}
    stage_rec_tax_rows: list[int] = []
    running_sub_refs: list[str] = []
    prev_sub_r: int | None = None
    stage_sub_meta: list[tuple[int, dict[str, Any], str, str]] = []

    for st in result["stages"]:
        comp_refs = [f"J{comp_cost_row_map[c['id']]}" for c in st["components"]]
        direct_expr = _chunked_sum(comp_refs)
        stage_line_refs: list[str] = list(comp_refs)
        prior_cum_refs: list[str] = [f"K{prev_sub_r}"] if prev_sub_r is not None else []
        stage_adder_row_map[st["id"]] = []
        stage_non_rec_tax_map[st["id"]] = []

        for adder in st["percentage_adders"]:
            r = s1.next_row()
            stage_adder_row_map[st["id"]].append(r)
            if adder["basis"] == "stage_direct":
                b_expr = direct_expr
            elif adder["basis"] == "stage_total":
                b_expr = _chunked_sum(stage_line_refs)
            else:
                b_expr = _chunked_sum(prior_cum_refs + stage_line_refs)
            ad_cached = float(adder["amount_target"])
            ad_name = _loc_txt(adder["name"])
            ad_src = _display_ref_url(adder.get("source_url"))
            s1.add_row(
                [
                    ("n", st["order"], ST_TXT_CENTER),
                    ("us", ad_name, ST_TXT),
                    ("s", "إضافة نسبية" if is_rtl else "ADDER", ST_TXT_CENTER),
                    ("us", _loc_txt(st["actor"]), ST_TXT),
                    ("us", adder["basis"], ST_TXT_CENTER),
                    ("n", float(adder["pct"]), ST_IN_PCT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("f", (f"ROUND(({b_expr})*F{r},{calc_dec})", ad_cached), ST_F_DEC2),
                    ("us", adder["confidence"], ST_TXT_CENTER),
                    _user_or_dash(ad_src, ST_TXT),
                ],
                row_idx=r,
                height=_calc_row_height([(ad_name, 38.0), (ad_src, 36.0)], min_ht=22.5),
            )
            stage_line_refs.append(f"J{r}")
            conf_cost_rows.append(r)
            _register_pillar_cell(adder.get("pillar") or (6 if has_pillars else 0), st, r)

        if st.get("margin"):
            m = st["margin"]
            r = s1.next_row()
            stage_margin_rows.append(r)
            stage_margin_row_map[st["id"]] = r
            if m["basis"] == "stage_direct":
                b_expr = direct_expr
            elif m["basis"] == "stage_total":
                b_expr = _chunked_sum(stage_line_refs)
            else:
                b_expr = _chunked_sum(prior_cum_refs + stage_line_refs)
            if m["mode"] == "markup":
                m_f = f"ROUND(({b_expr})*F{r},{calc_dec})"
            else:
                m_f = f"IF(F{r}>=1,NA(),ROUND((({b_expr})/(1-F{r}))-({b_expr}),{calc_dec}))"
            m_cached = float(m["amount_target"])
            m_lbl = _loc_txt(m["label"])
            m_src = _display_ref_url(m.get("source_url"))
            s1.add_row(
                [
                    ("n", st["order"], ST_TXT_CENTER_ALT),
                    ("us", m_lbl, ST_TXT_ALT),
                    ("s", "هامش مورد/مقاول" if is_rtl else "MARGIN", ST_TXT_CENTER_ALT),
                    ("us", _loc_txt(st["actor"]), ST_TXT_ALT),
                    ("us", f"{m['mode']} ({m['basis']})", ST_TXT_CENTER_ALT),
                    ("n", float(m["pct"]), ST_IN_PCT_ALT),
                    ("s", "", ST_TXT_ALT),
                    ("s", "", ST_TXT_ALT),
                    ("s", "", ST_TXT_ALT),
                    ("f", (m_f, m_cached), ST_F_DEC2_ALT),
                    ("us", m["confidence"], ST_TXT_CENTER_ALT),
                    _user_or_dash(m_src, ST_TXT_ALT),
                ],
                row_idx=r,
                height=_calc_row_height([(m_lbl, 38.0), (m_src, 36.0)], min_ht=22.5),
            )
            stage_line_refs.append(f"J{r}")
            conf_cost_rows.append(r)
            _register_pillar_cell(m.get("pillar") or st.get("margin_pillar") or st.get("pillar") or (6 if has_pillars else 0), st, r)

        rec_tax_objs: list[dict[str, Any]] = []
        for t in _stage_taxes_list(st):
            if t.get("recoverable", True):
                rec_tax_objs.append(t)
            else:
                r = s1.next_row()
                stage_non_rec_tax_rows.append(r)
                stage_non_rec_tax_map[st["id"]].append((r, t["basis"]))
                if t["basis"] == "stage_direct":
                    b_expr = direct_expr
                elif t["basis"] == "stage_total":
                    b_expr = _chunked_sum(stage_line_refs)
                else:
                    b_expr = _chunked_sum(prior_cum_refs + stage_line_refs)
                t_cached = float(t["amount_target"])
                t_name = _loc_txt(t["name"])
                t_src = _display_ref_url(t.get("source_url"))
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", t_name, ST_TXT),
                        ("s", "ضريبة غير مستردة" if is_rtl else "NON_REC_TAX", ST_TXT_CENTER),
                        ("us", _loc_txt(st["actor"]), ST_TXT),
                        ("us", t["basis"], ST_TXT_CENTER),
                        ("n", float(t["pct"]), ST_IN_PCT),
                        ("s", "", ST_TXT),
                        ("s", "", ST_TXT),
                        ("s", "", ST_TXT),
                        ("f", (f"ROUND(({b_expr})*F{r},{calc_dec})", t_cached), ST_F_DEC2),
                        ("us", t["confidence"], ST_TXT_CENTER),
                        _user_or_dash(t_src, ST_TXT),
                    ],
                    row_idx=r,
                    height=_calc_row_height([(t_name, 38.0), (t_src, 36.0)], min_ht=22.5),
                )
                stage_line_refs.append(f"J{r}")
                conf_cost_rows.append(r)
                _register_pillar_cell(6 if has_pillars else 0, st, r)

        sub_r = s1.next_row()
        stage_subtotal_rows.append(sub_r)
        running_sub_refs.append(f"J{sub_r}")
        cum_cell_expr = f"K{prev_sub_r}+J{sub_r}" if prev_sub_r is not None else f"J{sub_r}"
        stage_sub_meta.append((sub_r, st, _chunked_sum(stage_line_refs), cum_cell_expr))

        for rec_tax_obj in rec_tax_objs:
            rt_r = s1.next_row()
            stage_rec_tax_rows.append(rt_r)
            if rec_tax_obj["basis"] == "stage_direct":
                rt_base = direct_expr
            elif rec_tax_obj["basis"] == "stage_total":
                rt_base = f"J{sub_r}"
            else:
                rt_base = cum_cell_expr
            rt_cached = float(rec_tax_obj["amount_target"])
            rt_name = _loc_txt(rec_tax_obj["name"])
            rt_src = _display_ref_url(rec_tax_obj.get("source_url")) if rec_tax_obj.get("source_url") else ("خارج التكلفة المباشرة" if is_rtl else "Isolated outside Direct Cost")
            s1.add_row(
                [
                    ("n", st["order"], ST_TXT_CENTER),
                    ("us", rt_name, ST_TXT),
                    ("s", "ض.ق.م مستردة معزولة" if is_rtl else "RECOVERABLE_VAT", ST_TXT_CENTER),
                    ("us", _loc_txt(st["actor"]), ST_TXT),
                    ("us", rec_tax_obj["basis"], ST_TXT_CENTER),
                    ("n", float(rec_tax_obj["pct"]), ST_IN_PCT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("f", (f"ROUND(({rt_base})*F{rt_r},{calc_dec})", rt_cached), ST_F_DEC2),
                    ("s", "TRACKED_SEPARATELY", ST_TXT_CENTER),
                    _user_or_dash(rt_src, ST_TXT),
                ],
                row_idx=rt_r,
                height=_calc_row_height([(rt_name, 38.0), (rt_src, 36.0)], min_ht=22.5),
            )
        prev_sub_r = sub_r

    net_total_row = s1.next_row()
    wf_last_r = max(wf_first_r, net_total_row - 1)
    rec_total_row = s1.next_row()
    gross_total_row = s1.next_row()

    # Stage subtotal rows with exact share % referencing $J${net_total_row}
    net_boq_val = float(summ["net_unit_rate_ex_recoverable_tax"])
    sub_kind_lbl = "إجمالي المرحلة" if is_rtl else "STAGE_SUBTOTAL"
    for sub_r, st, sub_expr, cum_cell_expr in stage_sub_meta:
        sub_val = float(st["stage_net_addition"])
        cum_val = float(st["cumulative_net_cost"])
        shr_val = (sub_val / net_boq_val) if net_boq_val > 0 else 0.0
        st_name_disp = _loc_txt(st["name"])
        s1.add_row(
            [
                ("n", st["order"], ST_SUB_LBL),
                ("us", st_name_disp, ST_SUB_LBL),
                ("s", sub_kind_lbl, ST_SUB_LBL),
                ("us", _loc_txt(st["actor"]), ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("f", (f"IF($J${net_total_row}>0,J{sub_r}/$J${net_total_row},0)", shr_val), ST_SUB_PCT),
                ("f", (sub_expr, sub_val), ST_SUB_DEC2),
                ("f", (cum_cell_expr, cum_val), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
            ],
            row_idx=sub_r,
            height=_calc_row_height([(st_name_disp, 38.0)], min_ht=24.0),
        )

    wf_total_lbl = (
        "إجمالي التكلفة المباشرة الصافية لوحدة المقايسة"
        if is_rtl
        else "NET DIRECT COST PER BOQ UNIT"
    )
    if len(stage_subtotal_rows) > 180:
        share_total_expr = f'SUMIF($C${wf_first_r}:$C${wf_last_r},"{sub_kind_lbl}",$I${wf_first_r}:$I${wf_last_r})'
        net_total_expr = f'SUMIF($C${wf_first_r}:$C${wf_last_r},"{sub_kind_lbl}",$J${wf_first_r}:$J${wf_last_r})'
    else:
        share_refs = [f"I{sr}" for sr in stage_subtotal_rows]
        share_total_expr = _chunked_sum(share_refs)
        net_total_expr = _chunked_sum(running_sub_refs)
    s1.add_row(
        [
            ("s", "", ST_TOT_LBL),
            ("s", wf_total_lbl, ST_TOT_LBL),
            ("s", "", ST_TOT_LBL),
            ("us", asker, ST_TOT_LBL),
            ("s", "", ST_TOT_LBL),
            ("s", "", ST_TOT_LBL),
            ("s", "", ST_TOT_LBL),
            ("s", "", ST_TOT_LBL),
            ("f", (share_total_expr, 1.0 if net_boq_val > 0 else 0.0), ST_TOT_PCT),
            ("f", (net_total_expr, net_boq_val), ST_TOT_DEC2),
            ("f", (net_total_expr, net_boq_val), ST_TOT_DEC2),
            ("s", summ["aace_class"], ST_TOT_LBL),
        ],
        row_idx=net_total_row,
        height=27.0,
    )

    def _safe_s1_sum_expr(exprs: list[str], total_cached: float) -> str:
        if not exprs:
            return "0"
        inline = _chunked_sum(exprs)
        if len(inline) <= 5000:
            return inline
        return _alloc_audit_overflow_sum(exprs, prefix=f"{s1_q}!", total_cached=total_cached)

    rec_val = float(summ["recoverable_tax_per_unit"])
    emb_rec_cached = float(summ.get("embedded_recoverable_input_tax_per_unit") or 0.0)
    if len(stage_rec_tax_rows) > 180:
        rt_kind_lbl = "ض.ق.م مستردة معزولة" if is_rtl else "RECOVERABLE_VAT"
        st_rt_sum = f'SUMIF($C${wf_first_r}:$C${wf_last_r},"{rt_kind_lbl}",$J${wf_first_r}:$J${wf_last_r})'
        if emb_rec_comp_exprs:
            emb_rec_expr = _safe_s1_sum_expr(emb_rec_comp_exprs, emb_rec_cached)
            rec_total_expr = f"{st_rt_sum}+({emb_rec_expr})"
        else:
            rec_total_expr = st_rt_sum
    else:
        rec_refs = [f"J{r}" for r in stage_rec_tax_rows] + emb_rec_comp_exprs
        rec_total_expr = _safe_s1_sum_expr(rec_refs, rec_val)
    s1.add_row(
        [
            ("s", "", ST_TXT),
            (
                "s",
                "ضريبة القيمة المضافة المستردة (معزولة خارج التكلفة)"
                if is_rtl
                else "RECOVERABLE VAT (Isolated Outside Direct Cost)",
                ST_TXT,
            ),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
            ("f", (rec_total_expr, rec_val), ST_F_DEC2),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
        ],
        row_idx=rec_total_row,
        height=23.0,
    )

    gross_f = f"J{net_total_row}+J{rec_total_row}"
    gross_val = float(summ["gross_unit_rate_incl_tax"])

    s1.add_row(
        [
            ("s", "", ST_SUB_LBL),
            (
                "s",
                "إجمالي التدفق النقدي شامل الضريبة المستردة"
                if is_rtl
                else "TOTAL CASH OUTLAY INCL. RECOVERABLE VAT",
                ST_SUB_LBL,
            ),
            ("s", "", ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
            ("f", (gross_f, gross_val), ST_SUB_DEC2),
            ("s", "", ST_SUB_LBL),
            ("s", "", ST_SUB_LBL),
        ],
        row_idx=gross_total_row,
        height=24.0,
    )

    # -------------------------------------------------------------------------
    # Populate reserved Executive Summary rows (A:B merged label, C live value, D:E merged unit)
    # -------------------------------------------------------------------------
    net_eng_val = float(summ.get("net_engineering_unit_rate", net_boq_val))
    aace_disp = wrap_ltr_math(summ["aace_class"]) if is_rtl else summ["aace_class"]

    def _add_exec_row(
        row_num: int,
        label: str,
        formula_pair: tuple[str, float],
        unit_txt: str,
        lbl_st: int,
        val_st: int,
        unit_st: int,
        height: float = 23.0,
    ) -> None:
        s1.add_row(
            [
                ("s", label, lbl_st),
                ("s", "", lbl_st),
                ("f", formula_pair, val_st),
                ("us", unit_txt, unit_st),
                ("s", "", unit_st),
            ],
            row_idx=row_num,
            height=_calc_row_height([(label, 49.0)], min_ht=height),
        )
        s1.add_merge(f"A{row_num}:B{row_num}")
        s1.add_merge(f"D{row_num}:E{row_num}")

    _add_exec_row(
        r_sum_eng,
        f"التكلفة المباشرة الصافية للوحدة الهندسية (1 {eng_unit_disp})"
        if is_rtl
        else f"Net Direct Cost per Engineering Unit (1 {eng_unit_disp})",
        (f"IF($G$4>0,ROUND(C{r_sum_net}/$G$4,{cur_dec}),C{r_sum_net})", net_eng_val),
        eng_rate_disp,
        ST_TXT,
        ST_F_DEC2,
        ST_TXT_CENTER,
    )
    _add_exec_row(
        r_sum_net,
        "التكلفة المباشرة الصافية لوحدة المقايسة (بدون أرباح ومصاريف الجهة الطالبة والضريبة المستردة)"
        if is_rtl
        else "Net Direct Cost per BOQ Unit (Excl. Asker OH&P & Recoverable VAT)",
        (f"J{net_total_row}", net_boq_val),
        boq_rate_disp,
        ST_TOT_LBL,
        ST_TOT_DEC2,
        ST_TOT_CENTER,
        height=27.0,
    )
    _add_exec_row(
        r_sum_tot_proj,
        "إجمالي التكلفة المباشرة لكامل كمية المقايسة"
        if is_rtl
        else "Total Direct Cost for Full BOQ Quantity",
        (f"ROUND(C{r_sum_net}*$C$4,{cur_dec})", float(summ["total_project_net_cost"])),
        cur_disp,
        ST_SUB_LBL,
        ST_SUB_DEC2,
        ST_SUB_CENTER,
        height=24.0,
    )

    if len(stage_margin_rows) > 180:
        m_kind_lbl = "هامش مورد/مقاول" if is_rtl else "MARGIN"
        margins_sum_expr = f'SUMIF($C${wf_first_r}:$C${wf_last_r},"{m_kind_lbl}",$J${wf_first_r}:$J${wf_last_r})'
    else:
        margin_refs = [f"J{r}" for r in stage_margin_rows]
        margins_sum_expr = _chunked_sum(margin_refs)
    margins_val = float(summ["total_actor_margins_per_unit"])
    _add_exec_row(
        r_sum_margins,
        "هوامش الموردين ومقاولي الباطن المضمنة بالتكلفة"
        if is_rtl
        else "Upstream Supplier & Subcontractor Margins Included",
        (margins_sum_expr, margins_val),
        boq_rate_disp,
        ST_TXT_ALT,
        ST_F_DEC2_ALT,
        ST_TXT_CENTER_ALT,
    )

    emb_non_rec_cached = float(summ.get("embedded_non_recoverable_input_tax_per_unit") or 0.0)
    non_rec_val = float(summ["non_recoverable_tax_per_unit"]) + emb_non_rec_cached
    if len(stage_non_rec_tax_rows) > 180:
        nrt_kind_lbl = "ضريبة غير مستردة" if is_rtl else "NON_REC_TAX"
        st_nrt_sum = f'SUMIF($C${wf_first_r}:$C${wf_last_r},"{nrt_kind_lbl}",$J${wf_first_r}:$J${wf_last_r})'
        if emb_non_rec_comp_exprs:
            emb_nrt_expr = _safe_s1_sum_expr(emb_non_rec_comp_exprs, emb_non_rec_cached)
            non_rec_sum_expr = f"{st_nrt_sum}+({emb_nrt_expr})"
        else:
            non_rec_sum_expr = st_nrt_sum
    else:
        non_rec_refs = [f"J{r}" for r in stage_non_rec_tax_rows] + emb_non_rec_comp_exprs
        non_rec_sum_expr = _safe_s1_sum_expr(non_rec_refs, non_rec_val)
    _add_exec_row(
        r_sum_non_rec,
        "ضرائب غير مستردة محملة ضمن التكلفة المباشرة"
        if is_rtl
        else "Non-Recoverable Tax Included in Direct Cost",
        (non_rec_sum_expr, non_rec_val),
        boq_rate_disp,
        ST_TXT,
        ST_F_DEC2,
        ST_TXT_CENTER,
    )
    _add_exec_row(
        r_sum_rec,
        "ضريبة القيمة المضافة المستردة (معزولة خارج التكلفة المباشرة)"
        if is_rtl
        else "Recoverable VAT (Isolated Outside Direct Cost)",
        (f"J{rec_total_row}", rec_val),
        boq_rate_disp,
        ST_TXT_ALT,
        ST_F_DEC2_ALT,
        ST_TXT_CENTER_ALT,
    )
    _add_exec_row(
        r_sum_gross,
        "إجمالي التدفق النقدي للوحدة (شامل الضريبة المستردة)"
        if is_rtl
        else "Total Cash Outlay per Unit (Incl. Recoverable VAT)",
        (f"J{gross_total_row}", gross_val),
        boq_rate_disp,
        ST_SUB_LBL,
        ST_SUB_DEC2,
        ST_SUB_CENTER,
        height=24.0,
    )

    low_mult = round(1.0 + float(summ["confidence_band_low_pct"]) / 100.0, 6)
    high_mult = round(1.0 + float(summ["confidence_band_high_pct"]) / 100.0, 6)
    _add_exec_row(
        r_sum_low,
        "نطاق الثقة التقديري - الحد الأدنى"
        if is_rtl
        else "Estimate Confidence Band - Low Rate",
        (f"ROUND(C{r_sum_net}*{low_mult},{cur_dec})", float(summ["confidence_band_low_rate"])),
        f"{boq_rate_disp} ({aace_disp})",
        ST_TXT,
        ST_F_DEC2,
        ST_TXT_CENTER,
    )
    _add_exec_row(
        r_sum_high,
        "نطاق الثقة التقديري - الحد الأعلى"
        if is_rtl
        else "Estimate Confidence Band - High Rate",
        (f"ROUND(C{r_sum_net}*{high_mult},{cur_dec})", float(summ["confidence_band_high_rate"])),
        f"{boq_rate_disp} ({aace_disp})",
        ST_TXT_ALT,
        ST_F_DEC2_ALT,
        ST_TXT_CENTER_ALT,
    )

    # Populate 6-Pillar Breakdown table + prepare Native OOXML Horizontal BarChart
    chart_bundle: dict[str, Any] | None = None
    if pillar_reserved_rows:
        chart_cats: list[str] = []
        chart_vals: list[float] = []
        for idx_p, (rp, ps_item) in enumerate(pillar_reserved_rows):
            alt = (idx_p % 2 == 1)
            p_idx = int(ps_item["pillar"])
            p_boq = float(ps_item["amount_boq"])
            p_work = float(ps_item["amount_work"])
            p_shr = (p_boq / net_boq_val) if net_boq_val > 0 else 0.0
            p_refs_raw = pillar_cell_refs.get(p_idx) or []
            p_sum_expr = _chunked_sum(p_refs_raw)
            if len(p_sum_expr) > 6000:
                p_sum_expr = _alloc_audit_overflow_sum(p_refs_raw, prefix=f"{s1_q}!", total_cached=p_boq)
            p_lbl = _loc_txt(ps_item["title_ar"]) if is_rtl else ps_item["title_en"]
            chart_cats.append(p_lbl)
            chart_vals.append(p_boq)
            s1.add_row(
                [
                    ("us", p_lbl, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ("s", "", _z(alt, ST_TXT, ST_TXT_ALT)),
                    ("f", (f"IF($G$4>0,ROUND(D{rp}/$G$4,{cur_dec}),D{rp})", p_work), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                    ("f", (p_sum_expr, p_boq), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                    ("f", (f"IF($C${r_sum_net}>0,D{rp}/$C${r_sum_net},0)", p_shr), _z(alt, ST_F_PCT, ST_F_PCT_ALT)),
                ],
                row_idx=rp,
                height=_calc_row_height([(p_lbl, 49.0)], min_ht=23.0),
            )
            s1.add_merge(f"A{rp}:B{rp}")

        p_first_r = pillar_reserved_rows[0][0]
        p_last_r = pillar_reserved_rows[-1][0]
        chart_title = (
            f"توزيع التكلفة المباشرة حسب المحاور الستة ({boq_rate_disp})"
            if is_rtl
            else f"6-Pillar Direct Cost Breakdown ({boq_rate_disp})"
        )
        chart_series_name = f"التكلفة ({boq_rate_disp})" if is_rtl else f"Direct Cost ({boq_rate_disp})"
        chart_xml = _build_pillar_barchart_xml(
            chart_title=chart_title,
            cat_formula=f"{s1_q}!$A${p_first_r}:$A${p_last_r}",
            val_formula=f"{s1_q}!$D${p_first_r}:$D${p_last_r}",
            categories=chart_cats,
            values=chart_vals,
            series_name=chart_series_name,
            cur_dec=cur_dec,
        )
        # Anchor cleanly in Columns F..L (0-based col 5..12) alongside Executive Summary & 6-Pillar rows
        drawing_xml = _build_drawing_xml(
            from_col=5,
            from_row=max(5, r_exec_sec - 1),
            to_col=12,
            to_row=p_last_r,
            chart_rid="rId1",
        )
        s1.drawing_rid = "rId1"
        chart_bundle = {
            "sheet_idx": 1,
            "chart_xml": chart_xml,
            "drawing_xml": drawing_xml,
        }

    # Table E: Execution Method Comparison (Subcontractor vs In-House Direct Labor)
    exec_cmp = result.get("execution_comparison")
    if isinstance(exec_cmp, dict):
        s1.add_row([], height=10.0)
        ec_hdr = (
            "خامساً: مقارنة أسلوب التنفيذ (مقاول باطن مصنعيات مقابل عمالة الشركة الذاتية)"
            if is_rtl
            else "Table E: Execution Method Comparison (Subcontractor vs. In-House Direct Labor)"
        )
        r_se = s1.add_row([("s", ec_hdr, ST_SECTION)] + [("s", "", ST_SECTION)] * 11, height=26.0)
        s1.add_merge(f"A{r_se}:L{r_se}")
        ec_th = (
            [
                "#",
                "سيناريو التنفيذ / عنصر المقارنة",
                "الأثر",
                "النطاق",
                "الوعاء",
                "النسبة %",
                f"التكلفة ({cur_disp} لكل {eng_unit_disp})",
                "",
                "الوفر %",
                f"التكلفة ({cur_disp} لكل {unit_disp})",
                f"الإجمالي ({cur_disp})",
                "ملاحظات",
            ]
            if is_rtl
            else [
                "#",
                "Execution Method / Adjustment",
                "Effect",
                "Scope",
                "Basis",
                "Rate %",
                f"Rate ({cur}/{eng_unit})",
                "",
                "Saving %",
                f"Rate ({cur}/{unit})",
                f"Project Total ({cur})",
                "Notes",
            ]
        )
        s1.add_row([("s", h, ST_TH) for h in ec_th], height=28.0)

        sub_stage_ids = list(exec_cmp.get("subcontractor_stage_ids") or [])
        sub_wage_refs = [
            f"J{comp_cost_row_map[cid]}"
            for cid in (exec_cmp.get("direct_wage_component_ids") or [])
            if cid in comp_cost_row_map
        ]
        removed_refs: list[str] = []
        for sid in sub_stage_ids:
            for ar in stage_adder_row_map.get(sid) or []:
                removed_refs.append(f"J{ar}")
            if sid in stage_margin_row_map:
                removed_refs.append(f"J{stage_margin_row_map[sid]}")
        wage_sum_expr = _safe_s1_sum_expr(sub_wage_refs, float(exec_cmp.get("direct_wages_boq", 0.0)))
        removed_sum_expr = _safe_s1_sum_expr(removed_refs, float(exec_cmp.get("removed_subcon_adders_and_margins_boq", 0.0)))

        ins_pct_v = float(exec_cmp.get("direct_labor_social_insurance_pct", 0.0))
        ins_boq_v = float(exec_cmp.get("in_house_social_insurance_boq", 0.0))
        ins_work_v = float(exec_cmp.get("in_house_social_insurance_work", 0.0))
        ins_lbl_note = (
            _loc_txt(exec_cmp.get("direct_labor_social_insurance_label"))
            if exec_cmp.get("direct_labor_social_insurance_label")
            else ("نسبة قابلة للتعديل وفق قانون التأمينات المحلي" if is_rtl else "Editable permanent payroll social insurance %")
        )
        r_ins = s1.next_row()
        ins_lbl = (
            "تأمينات العمالة الدائمة للشركة (قابلة للتعديل في الخانة الزرقاء)"
            if is_rtl
            else "In-House Permanent Staff Social Insurance (Editable Blue %)"
        )
        s1.add_row(
            [
                ("s", "E1", ST_TXT_CENTER),
                ("s", ins_lbl, ST_TXT),
                ("s", "إضافة ذاتية" if is_rtl else "IN_HOUSE_INS", ST_TXT_CENTER),
                ("s", "الأجور الأساسية (بدون السهرات والبدلات)" if is_rtl else "Base Crew Wages (Excl. OT & Allowances)", ST_TXT),
                ("s", "direct_wages", ST_TXT_CENTER),
                ("n", ins_pct_v, ST_IN_PCT),
                ("f", (f"IF($G$4>0,ROUND(J{r_ins}/$G$4,{cur_dec}),J{r_ins})", ins_work_v), ST_F_DEC2),
                ("s", "", ST_TXT),
                ("s", "", ST_TXT),
                ("f", (f"ROUND(({wage_sum_expr})*F{r_ins},{calc_dec})", ins_boq_v), ST_F_DEC2),
                ("f", (f"ROUND(J{r_ins}*$C$4,{cur_dec})", round(ins_boq_v * float(proj["analysis_quantity"]), cur_dec)), ST_F_DEC2),
                _user_or_dash(ins_lbl_note, ST_TXT),
            ],
            row_idx=r_ins,
            height=_calc_row_height([(ins_lbl, 38.0), (ins_lbl_note, 36.0)], min_ht=24.0),
        )

        sub_boq_v = float(exec_cmp.get("subcontractor_net_boq", net_boq_val))
        sub_work_v = float(exec_cmp.get("subcontractor_net_work", net_eng_val))
        sub_tot_v = float(exec_cmp.get("subcontractor_total_project", float(summ["total_project_net_cost"])))
        r_sub = s1.next_row()
        s1.add_row(
            [
                ("s", "E2", ST_SUB_LBL),
                ("s", "التنفيذ بمقاول باطن مصنعيات (الوضع المعتمد)" if is_rtl else "Labor-Only Subcontractor (Baseline)", ST_SUB_LBL),
                ("s", "مقاول باطن" if is_rtl else "SUBCONTRACTOR", ST_SUB_LBL),
                ("s", "شامل التأمينات والتمويل والهامش" if is_rtl else "Incl. levies, financing & margin", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("f", (f"IF($G$4>0,ROUND(J{r_sub}/$G$4,{cur_dec}),J{r_sub})", sub_work_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
                ("n", 0.0, ST_SUB_PCT),
                ("f", (f"J{net_total_row}", sub_boq_v), ST_SUB_DEC2),
                ("f", (f"ROUND(J{r_sub}*$C$4,{cur_dec})", sub_tot_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
            ],
            row_idx=r_sub,
            height=24.0,
        )

        inh_boq_v = float(exec_cmp.get("in_house_net_boq", net_boq_val))
        inh_work_v = float(exec_cmp.get("in_house_net_work", net_eng_val))
        inh_tot_v = float(exec_cmp.get("in_house_total_project", float(summ["total_project_net_cost"])))
        # Build exact in-house formula mirroring engine.py stage cascade (handles Decree 418 & downstream cumulative stages)
        sub_id_set = set(sub_stage_ids)
        wage_id_set = set(exec_cmp.get("direct_wage_component_ids") or [])
        stage_sub_row_by_id = {st_o["id"]: sr_o for sr_o, st_o, _, _ in stage_sub_meta}
        needs_stage_cascade = False
        seen_swapped = False
        for st_obj in result["stages"]:
            sid_c = st_obj["id"]
            if sid_c in sub_id_set:
                seen_swapped = True
                if any(b in ("stage_total", "cumulative_cost") for _, b in stage_non_rec_tax_map.get(sid_c, [])):
                    needs_stage_cascade = True
            elif seen_swapped:
                if any(ad.get("basis") == "cumulative_cost" for ad in (st_obj.get("percentage_adders") or [])):
                    needs_stage_cascade = True
                if isinstance(st_obj.get("margin"), dict) and st_obj["margin"].get("basis") == "cumulative_cost":
                    needs_stage_cascade = True
                if any(b == "cumulative_cost" for _, b in stage_non_rec_tax_map.get(sid_c, [])):
                    needs_stage_cascade = True

        if not needs_stage_cascade:
            inh_boq_f = f"ROUND(J{net_total_row}-({removed_sum_expr})+J{r_ins},{calc_dec})"
        else:
            inh_run_expr = "0"
            saw_swap = False
            for st_obj in result["stages"]:
                sid_c = st_obj["id"]
                st_sub_r = stage_sub_row_by_id[sid_c]
                st_dir_refs = [f"J{comp_cost_row_map[c['id']]}" for c in st_obj["components"] if c["id"] in comp_cost_row_map]
                st_dir_expr = _chunked_sum(st_dir_refs)
                if sid_c in sub_id_set:
                    saw_swap = True
                    st_w_refs = [
                        f"J{comp_cost_row_map[c['id']]}"
                        for c in st_obj["components"]
                        if c["id"] in wage_id_set and c["id"] in comp_cost_row_map
                    ]
                    if st_w_refs:
                        st_pre_m = f"({st_dir_expr}+ROUND(({_chunked_sum(st_w_refs)})*F{r_ins},{calc_dec}))"
                    else:
                        st_pre_m = st_dir_expr
                    st_add_expr = st_pre_m
                    for nr_r, nr_basis in stage_non_rec_tax_map.get(sid_c, []):
                        if nr_basis == "stage_direct":
                            tb = st_dir_expr
                        elif nr_basis == "stage_total":
                            tb = st_pre_m
                        else:
                            tb = f"({inh_run_expr}+{st_pre_m})"
                        st_add_expr = f"({st_add_expr}+ROUND(({tb})*F{nr_r},{calc_dec}))"
                    inh_run_expr = st_add_expr if inh_run_expr == "0" else f"({inh_run_expr}+{st_add_expr})"
                elif not saw_swap:
                    inh_run_expr = f"J{st_sub_r}" if inh_run_expr == "0" else f"({inh_run_expr}+J{st_sub_r})"
                else:
                    has_cum_dep = (
                        any(ad.get("basis") == "cumulative_cost" for ad in (st_obj.get("percentage_adders") or []))
                        or (isinstance(st_obj.get("margin"), dict) and st_obj["margin"].get("basis") == "cumulative_cost")
                        or any(b == "cumulative_cost" for _, b in stage_non_rec_tax_map.get(sid_c, []))
                    )
                    if not has_cum_dep:
                        inh_run_expr = f"({inh_run_expr}+J{st_sub_r})"
                    else:
                        st_acc = st_dir_expr
                        ad_rows_c = stage_adder_row_map.get(sid_c) or []
                        for ad_obj, ad_r in zip(st_obj.get("percentage_adders") or [], ad_rows_c):
                            ab = ad_obj["basis"]
                            if ab == "stage_direct":
                                st_acc = f"({st_acc}+J{ad_r})"
                            elif ab == "stage_total":
                                st_acc = f"({st_acc}+ROUND(({st_acc})*F{ad_r},{calc_dec}))"
                            else:
                                st_acc = f"({st_acc}+ROUND(({inh_run_expr}+{st_acc})*F{ad_r},{calc_dec}))"
                        st_pre_m = st_acc
                        m_obj = st_obj.get("margin")
                        if isinstance(m_obj, dict) and sid_c in stage_margin_row_map:
                            mr_c = stage_margin_row_map[sid_c]
                            mb = m_obj["basis"]
                            if mb == "stage_direct":
                                mbase_e = st_dir_expr
                            elif mb == "stage_total":
                                mbase_e = st_pre_m
                            else:
                                mbase_e = f"({inh_run_expr}+{st_pre_m})"
                            if m_obj["mode"] == "markup":
                                m_e = f"ROUND(({mbase_e})*F{mr_c},{calc_dec})"
                            else:
                                m_e = f"ROUND((({mbase_e})/(1-F{mr_c}))-({mbase_e}),{calc_dec})"
                            st_acc = f"({st_acc}+{m_e})"
                        st_post_m = st_acc
                        for nr_r, nr_basis in stage_non_rec_tax_map.get(sid_c, []):
                            if nr_basis == "stage_direct":
                                tb = st_dir_expr
                            elif nr_basis == "stage_total":
                                tb = st_post_m
                            else:
                                tb = f"({inh_run_expr}+{st_post_m})"
                            st_acc = f"({st_acc}+ROUND(({tb})*F{nr_r},{calc_dec}))"
                        inh_run_expr = f"({inh_run_expr}+{st_acc})"
            inh_boq_f = f"ROUND({inh_run_expr},{calc_dec})"
        r_inh = s1.next_row()
        s1.add_row(
            [
                ("s", "E3", ST_SUB_LBL),
                ("s", "التنفيذ بعمالة الشركة الذاتية (بديل مقارن)" if is_rtl else "In-House Direct Labor (Alternative)", ST_SUB_LBL),
                ("s", "تنفيذ ذاتي" if is_rtl else "IN_HOUSE", ST_SUB_LBL),
                ("s", "بدون هامش وتمويل وتأمينات المقاولات" if is_rtl else "Excl. sub margin/financing/levies", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("f", (f"IF($G$4>0,ROUND(J{r_inh}/$G$4,{cur_dec}),J{r_inh})", inh_work_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
                ("f", (f"IF(J{r_sub}>0,(J{r_sub}-J{r_inh})/J{r_sub},0)", float(exec_cmp.get("savings_pct", 0.0)) / 100.0), ST_SUB_PCT),
                ("f", (inh_boq_f, inh_boq_v), ST_SUB_DEC2),
                ("f", (f"ROUND(J{r_inh}*$C$4,{cur_dec})", inh_tot_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
            ],
            row_idx=r_inh,
            height=24.0,
        )

        sav_boq_v = float(exec_cmp.get("savings_boq", 0.0))
        sav_work_v = float(exec_cmp.get("savings_work", 0.0))
        sav_tot_v = float(exec_cmp.get("savings_total_project", 0.0))
        sav_pct_v = float(exec_cmp.get("savings_pct", 0.0)) / 100.0
        st_sv_lbl = ST_SAV_LBL if sav_boq_v >= 0 else ST_TOT_LBL
        st_sv_num = ST_SAV_DEC2 if sav_boq_v >= 0 else ST_TOT_DEC2
        st_sv_pct = ST_SAV_PCT if sav_boq_v >= 0 else ST_TOT_PCT
        r_sav = s1.next_row()
        s1.add_row(
            [
                ("s", "E4", st_sv_lbl),
                ("s", "صافي الوفر / الفارق عند التنفيذ بعمالة الشركة الذاتية" if is_rtl else "Net Saving / Variance (In-House vs. Subcontractor)", st_sv_lbl),
                ("s", "الفارق الصافي" if is_rtl else "VARIANCE", st_sv_lbl),
                ("s", "", st_sv_lbl),
                ("s", "", st_sv_lbl),
                ("s", "", st_sv_lbl),
                ("f", (f"ROUND(G{r_sub}-G{r_inh},{cur_dec})", sav_work_v), st_sv_num),
                ("s", "", st_sv_lbl),
                ("f", (f"IF(J{r_sub}>0,(J{r_sub}-J{r_inh})/J{r_sub},0)", sav_pct_v), st_sv_pct),
                ("f", (f"ROUND(J{r_sub}-J{r_inh},{calc_dec})", sav_boq_v), st_sv_num),
                ("f", (f"ROUND(J{r_sav}*$C$4,{cur_dec})", sav_tot_v), st_sv_num),
                ("s", "موجب = وفر بالتنفيذ الذاتي" if is_rtl else "Positive = In-House Saving", st_sv_lbl),
            ],
            row_idx=r_sav,
            height=27.0,
        )

    # Ensure Sheet 1 rows are sorted in strictly ascending order by row index for OOXML validity
    s1.rows.sort(key=lambda item: item[0])
    _append_sheet_attribution_row(s1, is_rtl)

    # -------------------------------------------------------------------------
    # STEP C: Build Sheet 3 (Sensitivity, Verification Gate & Sources)
    # -------------------------------------------------------------------------
    s3_widths = [42.0, dyn_num_w, dyn_num_w, dyn_num_w, dyn_num_w, 50.0]
    s3 = _SheetBuilder(
        s3_title,
        col_widths=s3_widths,
        is_rtl=is_rtl,
        freeze_row=0,
        footer_text=sheet_footer,
        print_title_rows="$1:$1",
    )
    s3_banner = (
        f"تحليل الحساسية وبوابة التدقيق الهندسي والمصادر: {_loc_txt(proj['item_name'])}"
        if is_rtl
        else f"Sensitivity, Verification Audit & Provenance Sources: {proj['item_name']}"
    )
    s3.add_row([("us", s3_banner, ST_BANNER)] + [("s", "", ST_BANNER)] * 5, height=34.0)
    s3.add_merge("A1:F1")
    s3.add_row([], height=10.0)

    # 1. Verification Gate Checklist
    vgate = result.get("verification_gate") or {}
    if vgate.get("checks"):
        r_vg_sec = s3.add_row(
            [("s", "بوابة التدقيق والتحقق الهندسي الذاتي" if is_rtl else "Engineering Self-Audit & Verification Gate", ST_SECTION)]
            + [("s", "", ST_SECTION)] * 5,
            height=26.0,
        )
        s3.add_merge(f"A{r_vg_sec}:F{r_vg_sec}")
        r_vg_th = s3.add_row(
            [
                ("s", "عنصر الفحص" if is_rtl else "Verification Check", ST_TH),
                ("s", "الحالة" if is_rtl else "Status", ST_TH),
                ("s", "التفاصيل" if is_rtl else "Audit Detail", ST_TH),
                ("s", "", ST_TH),
                ("s", "", ST_TH),
                ("s", "", ST_TH),
            ],
            height=26.0,
        )
        s3.add_merge(f"C{r_vg_th}:F{r_vg_th}")
        for idx_c, chk in enumerate(vgate["checks"]):
            alt = (idx_c % 2 == 1)
            passed = bool(chk["passed"])
            st_lbl = ("مطابق" if passed else "يحتاج مراجعة") if is_rtl else ("PASS" if passed else "REVIEW")
            chk_lbl = _loc_txt(chk["label_ar"]) if is_rtl else chk["label_en"]
            chk_det = _loc_txt(chk["detail_ar"]) if is_rtl else chk["detail_en"]
            r_ck = s3.add_row(
                [
                    ("us", chk_lbl, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ("s", st_lbl, ST_BADGE_PASS if passed else ST_BADGE_WARN),
                    ("us", chk_det, _z(alt, ST_TXT, ST_TXT_ALT)),
                    ("s", "", _z(alt, ST_TXT, ST_TXT_ALT)),
                    ("s", "", _z(alt, ST_TXT, ST_TXT_ALT)),
                    ("s", "", _z(alt, ST_TXT, ST_TXT_ALT)),
                ],
                height=_calc_row_height([(chk_lbl, 42.0), (chk_det, 96.0)], min_ht=22.5),
            )
            s3.add_merge(f"C{r_ck}:F{r_ck}")
        s3.add_row([], height=10.0)

    # 2. Independent Market Reality Triangulation
    if result.get("market_reconciliation"):
        mr = result["market_reconciliation"]
        r_mr_sec = s3.add_row(
            [("s", "المقارنة بنطاق السوق المرجعي المستقل" if is_rtl else "Independent Market Reality Triangulation", ST_SECTION)]
            + [("s", "", ST_SECTION)] * 5,
            height=26.0,
        )
        s3.add_merge(f"A{r_mr_sec}:F{r_mr_sec}")
        s3.add_row(
            [
                ("s", "المؤشر" if is_rtl else "Benchmark", ST_TH),
                ("s", "القيمة" if is_rtl else "Value", ST_TH),
                ("s", "الوحدة / الحالة" if is_rtl else "Unit / Status", ST_TH),
                ("s", "", ST_TH),
                ("s", "", ST_TH),
                ("s", "", ST_TH),
            ],
            height=26.0,
        )
        r_mlo = s3.add_row(
            [
                ("s", "الحد الأدنى لنطاق السوق" if is_rtl else "Market Reference Low", ST_TXT),
                ("n", float(mr["market_low"]), ST_IN_DEC2),
                ("us", boq_rate_disp, ST_TXT_CENTER),
            ],
            height=23.0,
        )
        r_mhi = s3.add_row(
            [
                ("s", "الحد الأعلى لنطاق السوق" if is_rtl else "Market Reference High", ST_TXT_ALT),
                ("n", float(mr["market_high"]), ST_IN_DEC2_ALT),
                ("us", boq_rate_disp, ST_TXT_CENTER_ALT),
            ],
            height=23.0,
        )
        net_link = f"{s1_q}!$C${r_sum_net}"
        pos_f = f"IF((B{r_mhi}-B{r_mlo})>0,({net_link}-B{r_mlo})/(B{r_mhi}-B{r_mlo}),0.5)"
        pos_cached = float(mr["position_in_envelope_pct"]) / 100.0
        status_f = (
            f'IF({net_link}<B{r_mlo},"BELOW_MARKET_FLOOR",'
            f'IF({net_link}>B{r_mhi},"ABOVE_MARKET_CEILING","RECONCILED_WITHIN_MARKET"))'
        )
        s3.add_row(
            [
                ("s", "موقع التكلفة داخل نطاق السوق" if is_rtl else "Position Inside Market Range", ST_SUB_LBL),
                ("f", (pos_f, pos_cached), ST_LINK_DEC4),
                ("fs", (status_f, str(mr["status"])), ST_SUB_LBL),
            ],
            height=24.0,
        )
        s3.add_row([], height=10.0)

    # 2B. Quantity Breakpoints & Economies of Scale (25% / 100% / 250%)
    qty_bp = result.get("quantity_breakpoints") or {}
    bp_points = qty_bp.get("points") or []
    if bp_points:
        r_bp_sec = s3.add_row(
            [
                (
                    "s",
                    "حساسية الكميات واقتصاديات الحجم (تأثير البنود الثابتة عند 25% و 100% و 250%)"
                    if is_rtl
                    else "Quantity Breakpoints & Economies of Scale (25% / 100% / 250% of BOQ Qty)",
                    ST_SECTION,
                )
            ]
            + [("s", "", ST_SECTION)] * 5,
            height=26.0,
        )
        s3.add_merge(f"A{r_bp_sec}:F{r_bp_sec}")
        s3.add_row(
            [
                ("s", "نقطة الكمية" if is_rtl else "Volume Scenario", ST_TH),
                ("s", f"الكمية ({unit_disp})" if is_rtl else f"BOQ Qty ({unit})", ST_TH),
                ("s", f"سعر {eng_unit_disp} ({cur_disp})" if is_rtl else f"Rate / {eng_unit} ({cur})", ST_TH),
                ("s", f"سعر {unit_disp} ({cur_disp})" if is_rtl else f"Rate / {unit} ({cur})", ST_TH),
                ("s", f"الإجمالي ({cur_disp})" if is_rtl else f"Project Total ({cur})", ST_TH),
                ("s", "التغير % عن الكمية المعتمدة" if is_rtl else "Variance % vs. Baseline", ST_TH),
            ],
            height=27.0,
        )
        fixed_s1_expr = _chunked_sum(lump_sum_row_refs, prefix=f"{s1_q}!") if lump_sum_row_refs else "0"
        if len(fixed_s1_expr) > 6000:
            fixed_s1_expr = _alloc_audit_overflow_sum(
                lump_sum_row_refs,
                prefix=f"{s1_q}!",
                total_cached=float(qty_bp.get("fixed_cost_base_boq", 0.0)),
            )
        cascade_f = float(qty_bp.get("fixed_cascade_factor", 1.0))
        base_net_ref = f"{s1_q}!$C${r_sum_net}"
        qty_ref = f"{s1_q}!$C$4"
        conv_ref = f"{s1_q}!$G$4"
        for pt in bp_points:
            r_bp = s3.next_row()
            mult_v = float(pt["multiplier"])
            is_base_pt = abs(mult_v - 1.0) < 1e-9
            lbl_pt = pt["label_ar"] if is_rtl else pt["label_en"]
            st_lbl_p = ST_TOT_LBL if is_base_pt else ST_TXT
            st_num_p = ST_TOT_DEC2 if is_base_pt else ST_LINK_DEC2
            st_pct_p = ST_TOT_PCT if is_base_pt else ST_F_PCT
            q_f = f"ROUND({qty_ref}*{mult_v},4)"
            if is_base_pt or not lump_sum_row_refs:
                boq_f = base_net_ref
            else:
                inv_delta = round((1.0 / mult_v) - 1.0, 6)
                pt_cf = float(pt.get("cascade_factor", cascade_f))
                boq_f = f"ROUND({base_net_ref}+({fixed_s1_expr})*{pt_cf}*{inv_delta},{calc_dec})"
            eng_f = f"IF({conv_ref}>0,ROUND(D{r_bp}/{conv_ref},{cur_dec}),D{r_bp})"
            tot_f = f"ROUND(B{r_bp}*D{r_bp},{cur_dec})"
            dpct_f = f"IF({base_net_ref}>0,(D{r_bp}-{base_net_ref})/{base_net_ref},0)"
            s3.add_row(
                [
                    ("us", lbl_pt, st_lbl_p),
                    ("f", (q_f, float(pt["quantity_boq"])), st_num_p),
                    ("f", (eng_f, float(pt["net_work"])), st_num_p),
                    ("f", (boq_f, float(pt["net_boq"])), st_num_p),
                    ("f", (tot_f, float(pt["total_project_cost"])), st_num_p),
                    ("f", (dpct_f, float(pt["delta_pct"]) / 100.0), st_pct_p),
                ],
                row_idx=r_bp,
                height=24.0,
            )
        s3.add_row([], height=10.0)

    # 3. Sensitivity Drivers
    r_sn_sec = s3.add_row(
        [("s", "محركات الحساسية وتأثير تغير الأسعار على التكلفة المباشرة" if is_rtl else "Top Sensitivity Drivers (Impact on Direct Cost)", ST_SECTION)]
        + [("s", "", ST_SECTION)] * 5,
        height=26.0,
    )
    s3.add_merge(f"A{r_sn_sec}:F{r_sn_sec}")
    m10_lbl = "\u221210%"
    pct_m10 = f"{wrap_ltr_math(m10_lbl)} ({cur_disp})" if is_rtl else f"\u221210% ({cur})"
    pct_p10 = f"{wrap_ltr_math('Plus 10%')} ({cur_disp})" if is_rtl else f"Delta +10% ({cur})"
    pct_p20 = f"{wrap_ltr_math('Plus 20%')} ({cur_disp})" if is_rtl else f"Delta +20% ({cur})"
    s3.add_row(
        [
            ("s", "المحرك السعري" if is_rtl else "Cost Driver", ST_TH),
            ("s", "النوع" if is_rtl else "Type", ST_TH),
            ("us", pct_m10, ST_TH),
            ("us", pct_p10, ST_TH),
            ("us", pct_p20, ST_TH),
            ("s", "الأثر الهندسي" if is_rtl else "Impact Note", ST_TH),
        ],
        height=27.0,
    )
    for idx_d, drv in enumerate(result.get("sensitivity") or []):
        alt = (idx_d % 2 == 1)
        drv_nm = _loc_txt(drv["driver"])
        s3.add_row(
            [
                ("us", drv_nm, _z(alt, ST_TXT, ST_TXT_ALT)),
                ("us", drv["driver_type"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                ("n", float(drv["delta_minus_10_pct"]), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                ("n", float(drv["delta_plus_10_pct"]), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                ("n", float(drv["delta_plus_20_pct"]), _z(alt, ST_F_DEC2, ST_F_DEC2_ALT)),
                ("s", "تأثير مباشر وتراكمي على تكلفة الوحدة" if is_rtl else "Direct and cascading unit-rate impact", _z(alt, ST_TXT, ST_TXT_ALT)),
            ],
            height=_calc_row_height([(drv_nm, 42.0)], min_ht=22.5),
        )

    # 4. Data Confidence Breakdown via live SUMIFS
    s3.add_row([], height=10.0)
    r_cf_sec = s3.add_row(
        [("s", "توزيع موثوقية البيانات (SUMIFS)" if is_rtl else "Data Confidence Breakdown (SUMIFS)", ST_SECTION)]
        + [("s", "", ST_SECTION)] * 5,
        height=26.0,
    )
    s3.add_merge(f"A{r_cf_sec}:F{r_cf_sec}")
    s3.add_row(
        [
            ("s", "درجة الموثوقية" if is_rtl else "Confidence Tier", ST_TH),
            ("s", f"القيمة ({cur_disp})" if is_rtl else f"Amount ({cur})", ST_TH),
            ("s", "النسبة %" if is_rtl else "Share %", ST_TH),
        ],
        height=26.0,
    )
    min_conf_r = min(conf_cost_rows) if conf_cost_rows else 0
    max_conf_r = max(conf_cost_rows) if conf_cost_rows else 0
    conf_bk = result.get("confidence_breakdown") or {}
    for idx_t, (tier, tier_meta) in enumerate(conf_bk.items()):
        alt = (idx_t % 2 == 1)
        r_t = s3.next_row()
        t_amt = float(tier_meta.get("amount_target", tier_meta.get("amount", 0.0)) if isinstance(tier_meta, dict) else 0.0)
        t_shr = float(tier_meta.get("share_pct", 0.0) if isinstance(tier_meta, dict) else 0.0) / 100.0
        if min_conf_r > 0 and max_conf_r >= min_conf_r:
            amt_f = (
                f"SUMIFS({s1_q}!$J${min_conf_r}:$J${max_conf_r},"
                f"{s1_q}!$K${min_conf_r}:$K${max_conf_r},A{r_t})"
            )
            shr_f = f"IF({s1_q}!$C${r_sum_net}>0,B{r_t}/{s1_q}!$C${r_sum_net},0)"
        else:
            amt_f = "0"
            shr_f = "0"
        s3.add_row(
            [
                ("us", tier, _z(alt, ST_TXT, ST_TXT_ALT)),
                ("f", (amt_f, t_amt), _z(alt, ST_LINK_DEC2, ST_LINK_DEC2_ALT)),
                ("f", (shr_f, t_shr), _z(alt, ST_F_PCT, ST_F_PCT_ALT)),
            ],
            row_idx=r_t,
            height=23.0,
        )

    # 5. Sources & Provenance Ledger
    s3.add_row([], height=10.0)
    r_sr_sec = s3.add_row(
        [("s", "سجل المصادر والمراجع السعرية" if is_rtl else "Sources & Provenance Ledger", ST_SECTION)]
        + [("s", "", ST_SECTION)] * 5,
        height=26.0,
    )
    s3.add_merge(f"A{r_sr_sec}:F{r_sr_sec}")
    r_sr_th = s3.add_row(
        [
            ("s", "البند / المدخل" if is_rtl else "Stage / Input", ST_TH),
            ("s", "درجة الموثوقية" if is_rtl else "Confidence", ST_TH),
            ("s", "التاريخ" if is_rtl else "Date", ST_TH),
            ("s", "رابط المصدر المرجعي" if is_rtl else "Source URL / Reference", ST_TH),
            ("s", "", ST_TH),
            ("s", "", ST_TH),
        ],
        height=26.0,
    )
    s3.add_merge(f"D{r_sr_th}:F{r_sr_th}")
    for idx_s, src in enumerate(result.get("sources_ledger") or []):
        alt = (idx_s % 2 == 1)
        as_of_val = src.get("as_of")
        url_val = src.get("source_url")
        s_item = _loc_txt(src["item"])
        u_disp = url_val if url_val else ("مرجع هندسي" if is_rtl else "Engineering input")
        r_sr = s3.add_row(
            [
                ("us", s_item, _z(alt, ST_TXT, ST_TXT_ALT)),
                ("us", src["confidence"], _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                ("us", as_of_val, _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)) if as_of_val else ("s", "-", _z(alt, ST_TXT_CENTER, ST_TXT_CENTER_ALT)),
                ("us", url_val, _z(alt, ST_TXT, ST_TXT_ALT)) if url_val else ("s", u_disp, _z(alt, ST_TXT, ST_TXT_ALT)),
                ("s", "", _z(alt, ST_TXT, ST_TXT_ALT)),
                ("s", "", _z(alt, ST_TXT, ST_TXT_ALT)),
            ],
            height=_calc_row_height([(s_item, 42.0), (u_disp, 80.0)], min_ht=22.5),
        )
        s3.add_merge(f"D{r_sr}:F{r_sr}")

    _append_sheet_attribution_row(s3, is_rtl)

    # -------------------------------------------------------------------------
    # STEP D: Build veryHidden Provenance & Copyright Audit Sheet
    # -------------------------------------------------------------------------
    generated_at_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    s_audit = _SheetBuilder(
        "_CostAnatomy_Audit",
        col_widths=[34.0, 76.0, 18.0],
        is_rtl=is_rtl,
        freeze_row=0,
        state="veryHidden",
    )
    s_audit.add_row(
        [("s", f"{TOOL_LABEL} Provenance & Copyright Audit", ST_BANNER), ("s", "", ST_BANNER)],
        height=28.0,
    )
    s_audit.add_merge("A1:B1")
    s_audit.add_row([("s", "Property", ST_TH), ("s", "Value", ST_TH)], height=24.0)
    _audit_localized_keys = frozenset({"item_name", "asker_role", "location"})
    for k, v in build_audit_sheet_rows(result, generated_at_utc=generated_at_utc):
        val = _loc_txt(v) if k in _audit_localized_keys else v
        s_audit.add_row([("s", k, ST_TXT), ("us", val, ST_TXT)], height=21.0)
    for ov_row_idx, ov_formula, ov_cached in audit_overflow_rows:
        s_audit.add_row(
            [("s", "_overflow_chunk", ST_TXT), ("s", "", ST_TXT), ("f", (ov_formula, ov_cached), ST_F_DEC2)],
            row_idx=ov_row_idx,
            height=21.0,
        )

    custom_props = [
        ("CostAnatomy_Tool", TOOL_NAME),
        ("CostAnatomy_Version", TOOL_VERSION),
        ("CostAnatomy_Author", AUTHOR_NAME),
        ("CostAnatomy_Copyright", COPYRIGHT_NOTICE),
        ("CostAnatomy_Website", WEBSITE_URL),
        ("CostAnatomy_Repository", REPOSITORY_URL),
        ("CostAnatomy_License", LICENSE_SHORT),
        ("CostAnatomy_Commercial_Contact", COMMERCIAL_CONTACT),
        ("CostAnatomy_Item", str(proj.get("item_name") or "")),
        ("CostAnatomy_Analysis_Date", str(proj.get("analysis_date") or "")),
    ]
    doc_title = f"{XLSX_SUBJECT}: {proj['item_name']}"

    out = Path(output_path)
    _write_xlsx_package(
        [s1, s2, s3, s_audit],
        out,
        doc_title=doc_title,
        created_iso=generated_at_utc,
        custom_props=custom_props,
        chart_bundle=chart_bundle,
        styles_xml=_build_styles_xml(cur_dec=cur_dec),
    )
    return out
