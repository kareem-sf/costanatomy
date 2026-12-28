"""Pure Python Standard Library OOXML (.xlsx) QS Rate Build-Up exporter for CostAnatomy.

ZERO external dependencies (uses only math + re + zipfile + xml.sax.saxutils).
Follows Anthropic spreadsheet financial modeling conventions and Quantity Surveying Rate Build-Up cards:
  - Warm Engineering styling + Blue editable inputs, Black formulas, Green cross-sheet links
  - Cached <v> values written alongside every <f> formula cell for instant zero-error previewing
  - Automatic RTL (<sheetView rightToLeft="1"/> + Arabic UI) for Arabic & Mixed-language items,
    and LTR + English UI for pure English items
  - 3 linked visible worksheets (+ 1 veryHidden _CostAnatomy_Audit provenance sheet):
      1. Rate Build-Up / بطاقة بناء السعر (Executive Summary, Materials, Crew & Productivity,
         Equipment & Formwork Reuses, Stage Waterfall & Markups)
      2. Market Price Survey / سجل استقصاء السوق (Live MIN, MAX, AVERAGE, Discount & VAT normalization)
      3. Sensitivity & Audit / الحساسية والتدقيق والمصادر (Sensitivity, Triangulation, Verification Gate,
         SUMIFS Confidence Breakdown, Sources Ledger)
      4. _CostAnatomy_Audit (veryHidden provenance & copyright audit metadata)
"""

from __future__ import annotations

import datetime
import math
import re
import zipfile
from pathlib import Path
from typing import Any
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
    sanitize_rtl_text,
    wrap_ltr_math,
)


_ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_ILLEGAL_SHEET_CHARS_RE = re.compile(r"[:\\/?*\[\]]")
_WHITESPACE_CTRL_RE = re.compile(r"[\r\n\t]+")
_FORMULA_TRIGGER_RE = re.compile(r"^(?:[\t\r\n ]*[=+\-@]|[\t\r])")

# Style IDs in STYLES_XML
ST_EMPTY = 0
ST_BANNER = 1
ST_META = 2
ST_SECTION = 3
ST_TH = 4
ST_TXT = 5
ST_TXT_CENTER = 6
ST_IN_DEC2 = 7
ST_IN_DEC4 = 8
ST_IN_PCT = 9
ST_IN_HIGHLIGHT = 10
ST_F_DEC2 = 11
ST_F_DEC4 = 12
ST_F_PCT = 13
ST_LINK_DEC2 = 14
ST_LINK_DEC4 = 15
ST_SUB_LBL = 16
ST_SUB_DEC2 = 17
ST_SUB_PCT = 18
ST_TOT_LBL = 19
ST_TOT_DEC2 = 20
ST_TOT_PCT = 21
ST_ATTR_FOOT = 22
ST_ATTR_FOOT_RTL = 23


def _clean_xml_text(value: Any) -> str:
    txt = _ILLEGAL_XML_RE.sub("", str(value)).replace("\u2014", "-")
    return escape(txt, {'"': "&quot;", "'": "&apos;"})


def _clean_user_xml_text(value: Any) -> str:
    """Clean XML 1.0 illegal chars, replace em-dashes, and neutralize leading spreadsheet formula triggers."""
    txt = _ILLEGAL_XML_RE.sub("", str(value)).replace("\u2014", "-")
    if _FORMULA_TRIGGER_RE.match(txt):
        txt = "'" + txt
    return escape(txt, {'"': "&quot;", "'": "&apos;"})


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


def _chunked_sum(refs: list[str], prefix: str = "") -> str:
    """Chunk SUM arguments in groups of <=200 so Excel's 255-argument limit is never exceeded."""
    if not refs:
        return "0"
    prefixed = [f"{prefix}{ref}" for ref in refs]
    chunks = [f"SUM({','.join(prefixed[i:i + 200])})" for i in range(0, len(prefixed), 200)]
    return "+".join(chunks)


class _SheetBuilder:
    """Pure-stdlib OOXML worksheet builder with cached formula values, RTL view, and A4 print setup."""

    def __init__(
        self,
        name: str,
        col_widths: list[float],
        is_rtl: bool = False,
        freeze_row: int = 0,
        state: str = "visible",
        footer_text: str = "",
    ) -> None:
        self.name = _clean_sheet_name(name)
        self.col_widths = col_widths
        self.is_rtl = is_rtl
        self.freeze_row = freeze_row
        self.state = state
        self.footer_text = footer_text
        self.rows: list[tuple[int, float, list[str]]] = []
        self.merges: list[str] = []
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
        height: float = 21.0,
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
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
            f"{dim_xml}"
            f'<sheetViews><sheetView workbookViewId="0"{rtl_attr} showGridLines="1">{pane_xml}</sheetView></sheetViews>'
            '<sheetFormatPr defaultRowHeight="21"/>'
            f"{cols_block}"
            f"<sheetData>{rows_xml}</sheetData>"
            f"{merge_xml}"
            '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.65" header="0.25" footer="0.25"/>'
            '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
            f"{hf_xml}"
            "</worksheet>"
        )


STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="3">
    <numFmt numFmtId="164" formatCode="#,##0.00;(#,##0.00);&quot;-&quot;"/>
    <numFmt numFmtId="165" formatCode="#,##0.0000;(#,##0.0000);&quot;-&quot;"/>
    <numFmt numFmtId="166" formatCode="0.0%"/>
  </numFmts>
  <fonts count="10">
    <font><sz val="10"/><color rgb="FF141413"/><name val="Calibri"/></font>
    <font><b/><sz val="13"/><color rgb="FFFAF9F5"/><name val="Calibri"/></font>
    <font><sz val="9.5"/><color rgb="FF4A4843"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FF141413"/><name val="Calibri"/></font>
    <font><b/><sz val="10"/><color rgb="FF141413"/><name val="Calibri"/></font>
    <font><sz val="10"/><color rgb="FF1E40AF"/><name val="Calibri"/></font>
    <font><b/><sz val="10.5"/><color rgb="FF1E40AF"/><name val="Calibri"/></font>
    <font><sz val="10"/><color rgb="FF15803D"/><name val="Calibri"/></font>
    <font><b/><sz val="10.5"/><color rgb="FF141413"/><name val="Calibri"/></font>
    <font><sz val="8.5"/><color rgb="FF6E6A61"/><name val="Calibri"/></font>
  </fonts>
  <fills count="7">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF141413"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFAF9F5"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF3F1EA"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFCEEE8"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="7">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFE5E2D9"/></left>
      <right style="thin"><color rgb="FFE5E2D9"/></right>
      <top style="thin"><color rgb="FFE5E2D9"/></top>
      <bottom style="thin"><color rgb="FFE5E2D9"/></bottom>
    </border>
    <border>
      <left style="thin"><color rgb="FFD6D3C9"/></left>
      <right style="thin"><color rgb="FFD6D3C9"/></right>
      <top style="thin"><color rgb="FFD6D3C9"/></top>
      <bottom style="medium"><color rgb="FFC96442"/></bottom>
    </border>
    <border>
      <left/><right/><top/>
      <bottom style="medium"><color rgb="FFC96442"/></bottom>
    </border>
    <border>
      <left style="medium"><color rgb="FFD97706"/></left>
      <right style="medium"><color rgb="FFD97706"/></right>
      <top style="medium"><color rgb="FFD97706"/></top>
      <bottom style="medium"><color rgb="FFD97706"/></bottom>
    </border>
    <border>
      <left style="thin"><color rgb="FFD6D3C9"/></left>
      <right style="thin"><color rgb="FFD6D3C9"/></right>
      <top style="thin"><color rgb="FFC96442"/></top>
      <bottom style="double"><color rgb="FFC96442"/></bottom>
    </border>
    <border>
      <left/><right/>
      <top style="thin"><color rgb="FFE5E2D9"/></top>
      <bottom/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="24">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="3" fillId="0" borderId="3" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="4" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="164" fontId="5" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="5" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="5" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="6" fillId="5" borderId="4" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="7" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="7" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="164" fontId="4" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="4" fillId="4" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="8" fillId="6" borderId="5" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
    <xf numFmtId="164" fontId="8" fillId="6" borderId="5" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="8" fillId="6" borderId="5" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="9" fillId="3" borderId="6" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="9" fillId="3" borderId="6" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center" readingOrder="2" wrapText="1"/></xf>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>
"""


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
        height=20.0,
    )
    if ncols > 1:
        sheet.add_merge(f"A{r_attr}:{_col_letter(ncols)}{r_attr}")


def _write_xlsx_package(
    sheets: list[_SheetBuilder],
    output_path: Path,
    doc_title: str = XLSX_SUBJECT,
    created_iso: str = "",
    custom_props: list[tuple[str, str]] | None = None,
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
    for i, (sname, sh) in enumerate(zip(unique_names, sheets), start=1):
        state_attr = f' state="{_clean_xml_text(sh.state)}"' if sh.state and sh.state != "visible" else ""
        wb_sheets_parts.append(f'<sheet name="{_clean_xml_text(sname)}" sheetId="{i}"{state_attr} r:id="rId{i}"/>')
    wb_sheets = "".join(wb_sheets_parts)
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<bookViews><workbookView activeTab="0"/></bookViews>'
        f"<sheets>{wb_sheets}</sheets>"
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
        zf.writestr("xl/styles.xml", STYLES_XML)
        for i, sheet in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet.to_xml())


def export_to_xlsx(result: dict[str, Any], output_path: str | Path) -> Path:
    """Export CostAnatomy engine result to a 3-sheet QS Rate Build-Up .xlsx workbook plus a veryHidden _CostAnatomy_Audit provenance sheet."""
    proj = result["project"]
    summ = result["summary"]
    is_rtl = bool(proj.get("is_rtl", False))

    cur = proj["target_currency"]
    unit = proj["item_unit"]
    eng_unit = proj.get("engineering_unit") or unit
    eng_factor = float(proj.get("engineering_to_boq_factor", 1.0))
    asker = proj.get("asker_role") or ("المقاول الرئيسي" if is_rtl else "Main Contractor")
    loc_disp = proj.get("location") or ("غير محدد" if is_rtl else "N/A")
    date_disp = proj.get("analysis_date") or ("غير محدد" if is_rtl else "N/A")
    base_qty = float(proj.get("analysis_quantity_exact", proj["analysis_quantity"]))

    cur_disp = format_currency_label(cur, is_rtl)
    unit_disp = format_unit_label(unit, is_rtl)
    eng_unit_disp = format_unit_label(eng_unit, is_rtl)
    boq_rate_disp = format_rate_unit_label(cur, unit, is_rtl)
    eng_rate_disp = format_rate_unit_label(cur, eng_unit, is_rtl)

    def _loc_txt(val: Any) -> str:
        return sanitize_rtl_text(val) if is_rtl else str(val or "")

    s1_title = "بطاقة بناء السعر" if is_rtl else "Rate Build-Up"
    s2_title = "سجل استقصاء السوق" if is_rtl else "Market Price Survey"
    s3_title = "الحساسية والتدقيق والمصادر" if is_rtl else "Sensitivity & Audit"
    s1_q = _quote_sheet(s1_title)
    s2_q = _quote_sheet(s2_title)
    sheet_footer = xlsx_print_footer(is_rtl)

    # -------------------------------------------------------------------------
    # STEP A: Collect all Market Price Survey entries & build Sheet 2 first
    # -------------------------------------------------------------------------
    survey_entries: list[dict[str, Any]] = []
    fx_rates = result.get("fx_rates") or {}
    for fx_cur in sorted(fx_rates.keys()):
        norm_fx = fx_cur.strip().upper()
        if norm_fx == cur:
            continue
        fx_entry = fx_rates[fx_cur]
        fx_val = float(fx_entry["rate"] if isinstance(fx_entry, dict) else fx_entry)
        fx_url = fx_entry.get("source_url", "") if isinstance(fx_entry, dict) else ""
        fx_dt = fx_entry.get("as_of", "") if isinstance(fx_entry, dict) else ""
        fx_disp = format_currency_label(norm_fx, is_rtl)
        survey_entries.append(
            {
                "key": f"fx::{norm_fx}",
                "label": f"سعر الصرف ({fx_disp} مقابل {cur_disp})" if is_rtl else f"FX Rate ({norm_fx} to {cur})",
                "unit": f"{cur_disp} لكل {fx_disp}" if is_rtl else f"{cur}/{norm_fx}",
                "currency": cur_disp,
                "raw_quotes": [fx_val],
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
                    m_mean = sum(m_quotes) / float(len(m_quotes))
                    m_net = (m_mean * (1.0 - disc)) / (1.0 + rec_vat_strip)
                    survey_entries.append(
                        {
                            "key": f"crew::{cid}::{m_idx}",
                            "label": f"{cname} - {_loc_txt(m['role'])}",
                            "unit": "يوم" if is_rtl else "day",
                            "currency": ccur_disp,
                            "raw_quotes": m_quotes,
                            "disc_pct": disc,
                            "rec_vat_pct": rec_vat_strip,
                            "net_mean_cached": m_net,
                            "as_of": m.get("as_of") or comp.get("as_of") or "-",
                            "source_url": m.get("source_url") or comp.get("source_url") or "-",
                        }
                    )
            elif isinstance(bu, dict) and bu.get("type") == "equipment_productivity":
                r_quotes = [float(x) for x in (bu.get("rental_quotes") or [bu["daily_rental_mean"]])]
                r_mean = sum(r_quotes) / float(len(r_quotes))
                r_net = (r_mean * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"equip::{cid}",
                        "label": (f"إيجار يومي: {cname}" if is_rtl else f"Daily Rental: {cname}"),
                        "unit": "يوم" if is_rtl else "day",
                        "currency": ccur_disp,
                        "raw_quotes": r_quotes,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": r_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            elif isinstance(bu, dict) and bu.get("type") == "freight_trip":
                t_quotes = [float(x) for x in (bu.get("trip_quotes") or [bu["trip_cost_mean"]])]
                t_mean = sum(t_quotes) / float(len(t_quotes))
                t_net = (t_mean * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"freight::{cid}",
                        "label": (f"نولون النقلة: {cname}" if is_rtl else f"Trip Freight: {cname}"),
                        "unit": "نقلة" if is_rtl else "trip",
                        "currency": ccur_disp,
                        "raw_quotes": t_quotes,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": t_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            elif isinstance(bu, dict) and bu.get("type") == "worker_allowance":
                w_quotes = [float(x) for x in (bu.get("period_quotes") or [bu["period_cost_mean"]])]
                w_mean = sum(w_quotes) / float(len(w_quotes))
                w_net = (w_mean * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"allow::{cid}",
                        "label": cname,
                        "unit": format_unit_label(bu.get("period_unit") or comp["unit"], is_rtl),
                        "currency": ccur_disp,
                        "raw_quotes": w_quotes,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": w_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            elif isinstance(bu, dict) and bu.get("type") == "overtime_shift":
                ot_quotes = [float(x) for x in (bu.get("wage_quotes") or [bu["crew_daily_wage_mean"]])]
                ot_mean = sum(ot_quotes) / float(len(ot_quotes))
                ot_net = (ot_mean * (1.0 - disc)) / (1.0 + rec_vat_strip)
                survey_entries.append(
                    {
                        "key": f"ot::{cid}",
                        "label": (f"أجر الطاقم المرجعي للسهرة: {cname}" if is_rtl else f"Reference Crew Wage: {cname}"),
                        "unit": "يوم" if is_rtl else "day",
                        "currency": ccur_disp,
                        "raw_quotes": ot_quotes,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": ot_net,
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )
            else:
                raw_q = [float(x) for x in (ps.get("raw_quotes") or [comp["raw_unit_cost_input"]])]
                survey_entries.append(
                    {
                        "key": f"comp::{cid}",
                        "label": cname,
                        "unit": format_unit_label(comp["unit"], is_rtl),
                        "currency": ccur_disp,
                        "raw_quotes": raw_q,
                        "disc_pct": disc,
                        "rec_vat_pct": rec_vat_strip,
                        "net_mean_cached": float(comp["unit_cost_native"]),
                        "as_of": comp.get("as_of") or "-",
                        "source_url": comp.get("source_url") or "-",
                    }
                )

    max_q_len = max([3] + [len(e["raw_quotes"]) for e in survey_entries])
    n_qcols = min(8, max_q_len)
    # Trim any entry with >8 quotes down to its exact mean-preserving 8 or keep exact n_qcols
    if max_q_len > n_qcols:
        n_qcols = max_q_len

    s2_widths = [6.0, 32.0, 12.0, 9.0] + [14.0] * n_qcols + [14.0, 14.0, 15.0, 12.0, 14.0, 18.0, 13.0, 38.0]
    s2 = _SheetBuilder(s2_title, col_widths=s2_widths, is_rtl=is_rtl, freeze_row=4, footer_text=sheet_footer)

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
    s2.add_row([("us", s2_banner, ST_BANNER)] + [("s", "", ST_BANNER)] * (len(s2_widths) - 1), height=30.0)
    s2.add_row([("s", s2_note, ST_META)] + [("s", "", ST_META)] * (len(s2_widths) - 1), height=22.0)
    s2.next_row()

    q_headers = [
        (f"عرض {i}" if is_rtl else f"Quote {i}")
        for i in range(1, n_qcols + 1)
    ]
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
    s2.add_row([("s", h, ST_TH) for h in s2_th], height=26.0)

    col_q_start = 5  # E
    col_min = 4 + n_qcols + 1
    col_max = col_min + 1
    col_mean = col_min + 2
    col_disc = col_min + 3
    col_vat = col_min + 4
    col_net = col_min + 5
    net_col_ltr = _col_letter(col_net)
    min_col_ltr = _col_letter(col_min)
    max_col_ltr = _col_letter(col_max)
    mean_col_ltr = _col_letter(col_mean)
    disc_col_ltr = _col_letter(col_disc)
    vat_col_ltr = _col_letter(col_vat)

    s2_net_ref_by_key: dict[str, tuple[str, float]] = {}
    for idx, entry in enumerate(survey_entries, start=1):
        r = s2.next_row()
        q_list = entry["raw_quotes"]
        q_cells: list[tuple[str, Any, int]] = []
        for q_i in range(n_qcols):
            if q_i < len(q_list):
                q_cells.append(("n", q_list[q_i], ST_IN_DEC4))
            else:
                q_cells.append(("s", "", ST_IN_DEC4))

        q_range = f"{_col_letter(col_q_start)}{r}:{_col_letter(col_q_start + len(q_list) - 1)}{r}"
        q_min_v = min(q_list)
        q_max_v = max(q_list)
        q_mean_v = sum(q_list) / float(len(q_list))
        net_f = f"({mean_col_ltr}{r}*(1-{disc_col_ltr}{r}))/(1+{vat_col_ltr}{r})"

        row_cells: list[tuple[str, Any, int]] = [
            ("n", idx, ST_TXT_CENTER),
            ("us", entry["label"], ST_TXT),
            ("us", entry["unit"], ST_TXT_CENTER),
            ("us", entry["currency"], ST_TXT_CENTER),
            *q_cells,
            ("f", (f"MIN({q_range})", q_min_v), ST_F_DEC4),
            ("f", (f"MAX({q_range})", q_max_v), ST_F_DEC4),
            ("f", (f"AVERAGE({q_range})", q_mean_v), ST_F_DEC4),
            ("n", entry["disc_pct"], ST_IN_PCT),
            ("n", entry["rec_vat_pct"], ST_IN_PCT),
            ("f", (net_f, entry["net_mean_cached"]), ST_F_DEC4),
            ("us", entry["as_of"], ST_TXT_CENTER),
            ("us", entry["source_url"], ST_TXT),
        ]
        s2.add_row(row_cells, row_idx=r, height=21.0)
        s2_net_ref_by_key[entry["key"]] = (f"{s2_q}!{net_col_ltr}{r}", entry["net_mean_cached"])

    _append_sheet_attribution_row(s2, is_rtl)

    # -------------------------------------------------------------------------
    # STEP B: Build Sheet 1 (Rate Build-Up / بطاقة بناء السعر)
    # -------------------------------------------------------------------------
    s1_widths = [11.0, 34.0, 14.0, 13.0, 13.0, 13.0, 15.0, 16.0, 11.0, 18.0, 15.0, 32.0]
    s1 = _SheetBuilder(s1_title, col_widths=s1_widths, is_rtl=is_rtl, freeze_row=4, footer_text=sheet_footer)

    title_txt = (
        f"بطاقة بناء السعر الهندسي التفصيلي: {_loc_txt(proj['item_name'])}"
        if is_rtl
        else f"Engineering Rate Build-Up Card: {proj['item_name']}"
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

    s1.add_row([("us", title_txt, ST_BANNER)] + [("s", "", ST_BANNER)] * 11, height=30.0)
    s1.add_row([("us", meta_txt, ST_META)] + [("s", "", ST_META)] * 11, height=22.0)

    # Row 3: Color coding legend
    legend_txt = (
        "دليل الألوان القياسي: أزرق = مدخلات قابلة للتعديل | أخضر = ربط تلقائي من سجل استقصاء السوق | أسود = معادلات حسابية حية"
        if is_rtl
        else "Color Key: Blue = Editable Input | Green = Live Link from Market Price Survey | Black = Live Formula"
    )
    s1.add_row([("s", legend_txt, ST_META)] + [("s", "", ST_META)] * 11, height=20.0)

    # Row 4: Editable BOQ Quantity ($C$4) and Engineering-to-BOQ Conversion Factor ($G$4)
    qty_lbl = "كمية البند بالمقايسة (قابلة للتعديل):" if is_rtl else "BOQ Quantity (Editable):"
    conv_lbl = (
        f"معامل تحويل ({eng_unit_disp} إلى {unit_disp}):"
        if is_rtl
        else f"Unit Factor ({eng_unit_disp} to {unit_disp}):"
    )
    conv_unit_cell = f"{eng_unit_disp} لكل {unit_disp}" if is_rtl else f"{eng_unit_disp}/{unit_disp}"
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
            ("s", "", ST_EMPTY),
            ("s", "", ST_EMPTY),
            ("s", "", ST_EMPTY),
            ("s", "", ST_EMPTY),
        ],
        height=25.0,
    )

    s1.next_row()
    # Reserve rows for Executive Cost Summary (we will populate their exact cross-row formulas after Table D!)
    s1.add_row(
        [("s", "ملخص التكلفة المباشرة للبند" if is_rtl else "Executive Direct Cost Summary", ST_SECTION)]
        + [("s", "", ST_SECTION)] * 11,
        height=25.0,
    )
    s1.add_row(
        [
            ("s", "البيان" if is_rtl else "Cost Metric", ST_TH),
            ("s", "القيمة" if is_rtl else "Value", ST_TH),
            ("s", "الوحدة / ملاحظات" if is_rtl else "Unit / Basis", ST_TH),
        ],
        height=24.0,
    )
    r_sum_eng = s1.next_row()
    r_sum_net = s1.next_row()
    r_sum_tot_proj = s1.next_row()
    r_sum_margins = s1.next_row()
    r_sum_non_rec = s1.next_row()
    r_sum_rec = s1.next_row()
    r_sum_gross = s1.next_row()
    r_sum_low = s1.next_row()
    r_sum_high = s1.next_row()

    pillar_summary = result.get("pillar_summary") or []
    has_pillars = len(pillar_summary) > 0
    pillar_reserved_rows: list[tuple[int, dict[str, Any]]] = []
    pillar_cell_refs: dict[int, list[str]] = {p: [] for p in PILLAR_DEFS}
    if has_pillars:
        s1.next_row()
        s1.add_row(
            [("s", "توزيع التكلفة المباشرة حسب المحاور الهندسية الـ 6" if is_rtl else "6-Pillar Engineering Cost Breakdown", ST_SECTION)]
            + [("s", "", ST_SECTION)] * 11,
            height=25.0,
        )
        s1.add_row(
            [
                ("s", "المحور الهندسي" if is_rtl else "Engineering Pillar", ST_TH),
                ("s", f"تكلفة {eng_unit_disp}" if is_rtl else f"Cost/{eng_unit_disp}", ST_TH),
                ("s", f"تكلفة {unit_disp}" if is_rtl else f"Cost/{unit_disp}", ST_TH),
                ("s", "النسبة %" if is_rtl else "Share %", ST_TH),
            ],
            height=24.0,
        )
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

    def _fx_cell_for(ccur: str, fx_val: float) -> tuple[str, Any, int]:
        norm_c = ccur.strip().upper()
        if norm_c != cur and f"fx::{norm_c}" in s2_net_ref_by_key:
            ref_str, cached_fx = s2_net_ref_by_key[f"fx::{norm_c}"]
            return ("f", (ref_str, cached_fx), ST_LINK_DEC4)
        return ("n", fx_val, ST_IN_DEC4)

    def _track_embedded_input_vat(comp: dict[str, Any], g_ref: str, h_ref: str, i_ref: str) -> None:
        inc_t = float(comp.get("includes_tax_pct") or 0.0)
        if inc_t > 0.0:
            inc_repr = repr(inc_t)
            if comp.get("tax_recoverable", True) is not False:
                emb_rec_comp_exprs.append(f"ROUND({g_ref}*{h_ref}*{inc_repr}*{i_ref},2)")
            else:
                emb_non_rec_comp_exprs.append(f"ROUND({g_ref}*({h_ref}-({h_ref}/(1+{inc_repr})))*{i_ref},2)")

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
        src = comp.get("source_url") or _loc_txt(comp.get("notes")) or "-"
        return f"{lb_txt} | {src}" if lb_txt else src

    # -------------------------------------------------------------------------
    # TABLE A: Materials, Raw Inputs & Consumables
    # -------------------------------------------------------------------------
    if mat_items:
        s1.next_row()
        s1.add_row(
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
            height=25.0,
        )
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
        s1.add_row([("s", h, ST_TH) for h in th_a], height=26.0)

        for st, comp in mat_items:
            r = s1.next_row()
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
            _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}")

            s1.add_row(
                [
                    ("n", st["order"], ST_TXT_CENTER),
                    ("us", _loc_txt(comp["name"]), ST_TXT),
                    ("us", format_unit_label(comp["unit"], is_rtl), ST_TXT_CENTER),
                    ("n", d_val, ST_IN_DEC4),
                    ("n", float(comp["conversion_multiplier"]), ST_IN_DEC4),
                    ("n", float(comp["loss_multiplier"]), ST_IN_DEC4),
                    ("f", (g_formula, g_cached), ST_F_DEC4),
                    ("f", (s2_ref, s2_cached), ST_LINK_DEC4),
                    _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                    ("f", (f"ROUND(G{r}*H{r}*I{r},2)", j_cached), ST_F_DEC2),
                    ("us", comp["confidence"], ST_TXT_CENTER),
                    ("us", _comp_ref_note(comp), ST_TXT),
                ],
                row_idx=r,
            )
            comp_cost_row_map[cid] = r
            conf_cost_rows.append(r)
            _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE B: Labor Crews, Daily Wages, Site Hours & Productivity
    # -------------------------------------------------------------------------
    if crew_items:
        s1.next_row()
        s1.add_row(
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
            height=25.0,
        )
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
        s1.add_row([("s", h, ST_TH) for h in th_b], height=26.0)

        for st, comp in crew_items:
            cid = comp["id"]
            bu = comp.get("buildup")
            if isinstance(bu, dict) and bu.get("type") == "crew_productivity":
                member_rows: list[int] = []
                for m_idx, m in enumerate(bu["crew"]):
                    rm = s1.next_row()
                    member_rows.append(rm)
                    m_ref, m_cached = s2_net_ref_by_key[f"crew::{cid}::{m_idx}"]
                    cnt_v = float(m["count"])
                    line_daily_v = round(cnt_v * m_cached, 4)
                    s1.add_row(
                        [
                            ("n", st["order"], ST_TXT_CENTER),
                            ("us", f"  - {_loc_txt(m['role'])}", ST_TXT),
                            ("s", "فرد لكل يوم" if is_rtl else "person-day", ST_TXT_CENTER),
                            ("n", cnt_v, ST_IN_DEC4),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "", ST_TXT_CENTER),
                            ("f", (f"ROUND(D{rm}*H{rm},4)", line_daily_v), ST_F_DEC2),
                            ("f", (m_ref, m_cached), ST_LINK_DEC2),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "", ST_TXT_CENTER),
                            ("s", "CREW_MEMBER", ST_TXT_CENTER),
                            ("us", m.get("source_url") or comp.get("source_url") or "-", ST_TXT),
                        ],
                        row_idx=rm,
                    )

                sh_meta = bu.get("site_hours")
                r_sh: int | None = None
                conv_loss_m = float(comp["conversion_multiplier"]) * float(comp["loss_multiplier"])
                sf_exact = float(bu.get("site_factor_exact", bu["site_factor"]))
                site_mult = sf_exact * conv_loss_m
                if isinstance(sh_meta, dict):
                    r_sh = s1.next_row()
                    paid_hv = float(sh_meta.get("paid_shift_hours", 8.0))
                    net_hv = float(sh_meta.get("net_productive_hours", 8.0))
                    sh_lbl = (
                        "  - ساعات الوردية المدفوعة مقابل ساعات الإنتاج الصافية بالموقع"
                        if is_rtl
                        else "  - Paid Shift Hours vs. Net Productive Site Hours"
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
                            ("us", sh_rsn, ST_TXT),
                        ],
                        row_idx=r_sh,
                    )

                r = s1.next_row()
                rm_first, rm_last = member_rows[0], member_rows[-1]
                d_out = float(bu["daily_output"])
                crew_daily_cached = float(comp["unit_cost_native"])
                scale_expr = "*$G$4" if (comp.get("basis_unit") == "engineering") else ""
                scale_val = eng_factor if (comp.get("basis_unit") == "engineering") else 1.0
                if r_sh is not None:
                    e_cell: tuple[str, Any, int] = (
                        "f",
                        (f"IF(E{r_sh}>0,ROUND(D{r_sh}/E{r_sh},12)*{repr(conv_loss_m)},0)", site_mult),
                        ST_F_DEC4,
                    )
                else:
                    e_cell = ("n", site_mult, ST_IN_DEC4)

                if comp.get("cost_basis") == "lump_sum_amortized":
                    h_formula = f"IF(AND($C$4>0,F{r}>0),(G{r}*ROUND(E{r}/F{r},12))/$C$4,0)"
                    h_cached = (crew_daily_cached * round(site_mult / d_out, 12)) / base_qty
                else:
                    h_formula = f"IF(F{r}>0,(G{r}*ROUND(E{r}/F{r},12)){scale_expr},0)"
                    h_cached = (crew_daily_cached * round(site_mult / d_out, 12)) * scale_val

                j_cached = float(comp["cost_target"])
                prod_ref = _loc_txt(bu.get("productivity_source")) or bu.get("productivity_source_url") or comp.get("source_url") or "-"
                out_u_lbl = format_unit_label(bu["output_unit"], is_rtl)
                prod_unit_cell = f"{out_u_lbl} لكل يوم" if is_rtl else f"{out_u_lbl}/day"
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_SUB_LBL),
                        ("us", prod_unit_cell, ST_TXT_CENTER),
                        ("f", (f"SUM(D{rm_first}:D{rm_last})", sum(float(x["count"]) for x in bu["crew"])), ST_F_DEC4),
                        e_cell,
                        ("n", d_out, ST_IN_DEC4),
                        ("f", (f"ROUND(SUM(G{rm_first}:G{rm_last}),4)", crew_daily_cached), ST_F_DEC2),
                        ("f", (h_formula, h_cached), ST_F_DEC4),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(H{r}*I{r},2)", j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", prod_ref, ST_TXT),
                    ],
                    row_idx=r,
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
                _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}")
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_TXT),
                        ("us", format_unit_label(comp["unit"], is_rtl), ST_TXT_CENTER),
                        ("n", d_val, ST_IN_DEC4),
                        ("n", float(comp["conversion_multiplier"]), ST_IN_DEC4),
                        ("n", float(comp["loss_multiplier"]), ST_IN_DEC4),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC4),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(G{r}*H{r}*I{r},2)", j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", _comp_ref_note(comp), ST_TXT),
                    ],
                    row_idx=r,
                )
                comp_cost_row_map[cid] = r
                conf_cost_rows.append(r)
                _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE B2: Worker Housing, Transport, Subsistence, PPE & Overtime Shifts
    # -------------------------------------------------------------------------
    if burden_ot_items:
        s1.next_row()
        s1.add_row(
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
            height=25.0,
        )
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
        s1.add_row([("s", h, ST_TH) for h in th_b2], height=26.0)

        for st, comp in burden_ot_items:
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
                j_formula = f"ROUND(({gross_expr})*{rate_expr}*I{r},2)"
                j_cached = float(comp["cost_target"])
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_TXT),
                        ("us", format_unit_label(bu.get("period_unit") or comp["unit"], is_rtl), ST_TXT_CENTER),
                        ("n", extra_v, ST_IN_DEC2),
                        ("n", ws_v, ST_IN_DEC4),
                        ("n", dp_v, ST_IN_DEC4),
                        ("n", pmd_v, ST_IN_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC2),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (j_formula, j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", comp.get("source_url") or "-", ST_TXT),
                    ],
                    row_idx=r,
                )
                comp_cost_row_map[cid] = r
                conf_cost_rows.append(r)
                _register_pillar_cell(comp.get("pillar"), st, r)
            else:
                # overtime_shift: 1 editable parameter row + 1 live cost row
                r_ot1 = s1.next_row()
                ot_param_lbl = (
                    "  - محددات السهرة (ساعات الوردية / ساعات السهرة / المعامل / أفراد السهرة / وجبة الفرد)"
                    if is_rtl
                    else "  - Overtime Params (Std Hrs / OT Hrs / Mult / Headcount / Meal Cost)"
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
                        ("us", comp.get("source_url") or "-", ST_TXT),
                    ],
                    row_idx=r_ot1,
                )

                r = s1.next_row()
                s2_ref, s2_cached = s2_net_ref_by_key[f"ot::{cid}"]
                occ_v = float(bu["occurrence_share"])
                d_out = float(bu["daily_output"])
                e_cached = float(comp["unit_cost_native"])
                g_cached = float(comp["gross_qty_per_unit"])
                j_cached = float(comp["cost_target"])
                meal_mult_expr = "" if abs(net_mult_c - 1.0) < 1e-12 else f"*{repr(net_mult_c)}"
                e_formula = f"IF(D{r_ot1}>0,ROUND(D{r}*(((H{r}/D{r_ot1})*E{r_ot1}*F{r_ot1})+(G{r_ot1}*H{r_ot1}{meal_mult_expr})),4),0)"
                if cost_basis == "lump_sum_amortized":
                    g_formula = f"IF(AND($C$4>0,F{r}>0),(ROUND(1/F{r},12)/$C$4)*{repr(cl_mult)},0)"
                elif basis_unit == "engineering":
                    g_formula = f"IF(F{r}>0,ROUND(1/F{r},12)*$G$4*{repr(cl_mult)},0)"
                else:
                    g_formula = f"IF(F{r}>0,ROUND(1/F{r},12)*{repr(cl_mult)},0)"
                out_u_lbl = format_unit_label(bu["output_unit"], is_rtl)
                prod_unit_cell = f"{out_u_lbl} لكل يوم" if is_rtl else f"{out_u_lbl}/day"
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_SUB_LBL),
                        ("us", prod_unit_cell, ST_TXT_CENTER),
                        ("n", occ_v, ST_IN_PCT),
                        ("f", (e_formula, e_cached), ST_F_DEC2),
                        ("n", d_out, ST_IN_DEC4),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC2),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(G{r}*E{r}*I{r},2)", j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", comp.get("source_url") or "-", ST_TXT),
                    ],
                    row_idx=r,
                )
                comp_cost_row_map[cid] = r
                conf_cost_rows.append(r)
                _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE C: Equipment, Formwork Reuses, Freight Trips & QC
    # -------------------------------------------------------------------------
    if equip_items:
        s1.next_row()
        s1.add_row(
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
            height=25.0,
        )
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
        s1.add_row([("s", h, ST_TH) for h in th_c], height=26.0)

        for st, comp in equip_items:
            r = s1.next_row()
            cid = comp["id"]
            bu = comp.get("buildup")
            btype = bu.get("type") if isinstance(bu, dict) else None

            if btype == "equipment_productivity" and isinstance(bu, dict):
                s2_ref, s2_cached = s2_net_ref_by_key[f"equip::{cid}"]
                eq_cnt = float(bu["equipment_count"])
                fuel_op = float(bu["daily_fuel_cost"]) + float(bu["daily_operator_cost"])
                d_out = float(bu["daily_output"])
                site_mult = float(bu["site_factor"]) * float(comp["conversion_multiplier"]) * float(comp["loss_multiplier"])
                scale_expr = "*$G$4" if (comp.get("basis_unit") == "engineering") else ""
                g_cached = float(comp["gross_qty_per_unit"])
                g_formula = f"IF(F{r}>0,ROUND({repr(site_mult)}/F{r},12){scale_expr},0)"
                j_formula = f"ROUND(G{r}*ROUND(D{r}*(H{r}+E{r}),4)*I{r},2)"
                j_cached = float(comp["cost_target"])
                out_u_lbl = format_unit_label(bu["output_unit"], is_rtl)
                prod_unit_cell = f"{out_u_lbl} لكل يوم" if is_rtl else f"{out_u_lbl}/day"
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_TXT),
                        ("us", prod_unit_cell, ST_TXT_CENTER),
                        ("n", eq_cnt, ST_IN_DEC4),
                        ("n", fuel_op, ST_IN_DEC2),
                        ("n", d_out, ST_IN_DEC4),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC2),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (j_formula, j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", comp.get("source_url") or "-", ST_TXT),
                    ],
                    row_idx=r,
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
                j_formula = f"ROUND(G{r}*{rate_expr}*I{r},2)"
                j_cached = float(comp["cost_target"])
                p_u_lbl = format_unit_label(bu.get("payload_unit") or comp["unit"], is_rtl)
                trip_u_lbl = f"{p_u_lbl} لكل نقلة" if is_rtl else f"{p_u_lbl}/trip"
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_TXT),
                        ("us", trip_u_lbl, ST_TXT_CENTER),
                        ("n", mat_qf, ST_IN_DEC4),
                        ("n", cap_f, ST_IN_DEC4),
                        ("n", unload_f, ST_IN_DEC2),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC2),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (j_formula, j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", _comp_ref_note(comp), ST_TXT),
                    ],
                    row_idx=r,
                )
            elif btype == "reuses" and isinstance(bu, dict):
                s2_ref, s2_cached = s2_net_ref_by_key[f"comp::{cid}"]
                mat_q = float(bu["material_qty_per_use"])
                reuses_n = float(bu["reuses_count"])
                conv_m = float(comp["conversion_multiplier"])
                loss_m = float(comp["loss_multiplier"])
                scale_expr = "*$G$4" if (comp.get("basis_unit") == "engineering") else ""
                g_formula = f"IF(E{r}>0,ROUND(D{r}/E{r},12)*{repr(conv_m)}*F{r}{scale_expr},0)"
                g_cached = float(comp["gross_qty_per_unit"])
                j_cached = float(comp["cost_target"])
                _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}")
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_TXT),
                        ("us", format_unit_label(comp["unit"], is_rtl), ST_TXT_CENTER),
                        ("n", mat_q, ST_IN_DEC4),
                        ("n", reuses_n, ST_IN_DEC4),
                        ("n", loss_m, ST_IN_DEC4),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC4),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(G{r}*H{r}*I{r},2)", j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", _comp_ref_note(comp), ST_TXT),
                    ],
                    row_idx=r,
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
                _track_embedded_input_vat(comp, f"G{r}", f"H{r}", f"I{r}")
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", _loc_txt(comp["name"]), ST_TXT),
                        ("us", format_unit_label(comp["unit"], is_rtl), ST_TXT_CENTER),
                        ("n", d_val, ST_IN_DEC4),
                        ("n", float(comp["conversion_multiplier"]), ST_IN_DEC4),
                        ("n", float(comp["loss_multiplier"]), ST_IN_DEC4),
                        ("f", (g_formula, g_cached), ST_F_DEC4),
                        ("f", (s2_ref, s2_cached), ST_LINK_DEC4),
                        _fx_cell_for(comp["currency"], float(comp["fx_rate"])),
                        ("f", (f"ROUND(G{r}*H{r}*I{r},2)", j_cached), ST_F_DEC2),
                        ("us", comp["confidence"], ST_TXT_CENTER),
                        ("us", _comp_ref_note(comp), ST_TXT),
                    ],
                    row_idx=r,
                )

            comp_cost_row_map[cid] = r
            conf_cost_rows.append(r)
            _register_pillar_cell(comp.get("pillar"), st, r)

    # -------------------------------------------------------------------------
    # TABLE D: Stage Waterfall, Upstream Markups & Statutory Taxes
    # -------------------------------------------------------------------------
    s1.next_row()
    s1.add_row(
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
        height=25.0,
    )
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
    s1.add_row([("s", h, ST_TH) for h in th_d], height=26.0)

    stage_subtotal_rows: list[int] = []
    stage_margin_rows: list[int] = []
    stage_adder_row_map: dict[str, list[int]] = {}
    stage_margin_row_map: dict[str, int] = {}
    lump_sum_row_refs: list[str] = []
    for st in result["stages"]:
        for c in st["components"]:
            if c.get("cost_basis") == "lump_sum_amortized" and float(c.get("cost_target", 0.0)) > 0.0 and c["id"] in comp_cost_row_map:
                lump_sum_row_refs.append(f"J{comp_cost_row_map[c['id']]}")
    stage_non_rec_tax_rows: list[int] = []
    stage_rec_tax_rows: list[int] = []
    running_sub_refs: list[str] = []
    stage_sub_meta: list[tuple[int, dict[str, Any], str, list[str]]] = []

    for st in result["stages"]:
        comp_refs = [f"J{comp_cost_row_map[c['id']]}" for c in st["components"]]
        direct_expr = _chunked_sum(comp_refs)
        stage_line_refs: list[str] = list(comp_refs)
        stage_adder_row_map[st["id"]] = []

        for adder in st["percentage_adders"]:
            r = s1.next_row()
            stage_adder_row_map[st["id"]].append(r)
            if adder["basis"] == "stage_direct":
                b_expr = direct_expr
            elif adder["basis"] == "stage_total":
                b_expr = _chunked_sum(stage_line_refs)
            else:
                b_expr = _chunked_sum(running_sub_refs + stage_line_refs)
            ad_cached = float(adder["amount_target"])
            s1.add_row(
                [
                    ("n", st["order"], ST_TXT_CENTER),
                    ("us", adder["name"], ST_TXT),
                    ("s", "إضافة نسبية" if is_rtl else "ADDER", ST_TXT_CENTER),
                    ("us", st["actor"], ST_TXT),
                    ("us", adder["basis"], ST_TXT_CENTER),
                    ("n", float(adder["pct"]), ST_IN_PCT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("f", (f"ROUND(({b_expr})*F{r},2)", ad_cached), ST_F_DEC2),
                    ("us", adder["confidence"], ST_TXT_CENTER),
                    ("us", adder.get("source_url") or "-", ST_TXT),
                ],
                row_idx=r,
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
                b_expr = _chunked_sum(running_sub_refs + stage_line_refs)
            if m["mode"] == "markup":
                m_f = f"ROUND(({b_expr})*F{r},2)"
            else:
                m_f = f"IF(F{r}>=1,NA(),ROUND((({b_expr})/(1-F{r}))-({b_expr}),2))"
            m_cached = float(m["amount_target"])
            s1.add_row(
                [
                    ("n", st["order"], ST_TXT_CENTER),
                    ("us", m["label"], ST_TXT),
                    ("s", "هامش مورد/مقاول" if is_rtl else "MARGIN", ST_TXT_CENTER),
                    ("us", st["actor"], ST_TXT),
                    ("us", f"{m['mode']} ({m['basis']})", ST_TXT_CENTER),
                    ("n", float(m["pct"]), ST_IN_PCT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("f", (m_f, m_cached), ST_F_DEC2),
                    ("us", m["confidence"], ST_TXT_CENTER),
                    ("us", m.get("source_url") or "-", ST_TXT),
                ],
                row_idx=r,
            )
            stage_line_refs.append(f"J{r}")
            conf_cost_rows.append(r)
            _register_pillar_cell(m.get("pillar") or st.get("margin_pillar") or st.get("pillar") or (6 if has_pillars else 0), st, r)

        rec_tax_obj = None
        if st.get("tax"):
            t = st["tax"]
            if t["recoverable"]:
                rec_tax_obj = t
            else:
                r = s1.next_row()
                stage_non_rec_tax_rows.append(r)
                if t["basis"] == "stage_direct":
                    b_expr = direct_expr
                elif t["basis"] == "stage_total":
                    b_expr = _chunked_sum(stage_line_refs)
                else:
                    b_expr = _chunked_sum(running_sub_refs + stage_line_refs)
                t_cached = float(t["amount_target"])
                s1.add_row(
                    [
                        ("n", st["order"], ST_TXT_CENTER),
                        ("us", t["name"], ST_TXT),
                        ("s", "ضريبة غير مستردة" if is_rtl else "NON_REC_TAX", ST_TXT_CENTER),
                        ("us", st["actor"], ST_TXT),
                        ("us", t["basis"], ST_TXT_CENTER),
                        ("n", float(t["pct"]), ST_IN_PCT),
                        ("s", "", ST_TXT),
                        ("s", "", ST_TXT),
                        ("s", "", ST_TXT),
                        ("f", (f"ROUND(({b_expr})*F{r},2)", t_cached), ST_F_DEC2),
                        ("us", t["confidence"], ST_TXT_CENTER),
                        ("s", "-", ST_TXT),
                    ],
                    row_idx=r,
                )
                stage_line_refs.append(f"J{r}")
                conf_cost_rows.append(r)
                _register_pillar_cell(6 if has_pillars else 0, st, r)

        sub_r = s1.next_row()
        stage_subtotal_rows.append(sub_r)
        running_sub_refs.append(f"J{sub_r}")
        stage_sub_meta.append((sub_r, st, _chunked_sum(stage_line_refs), list(running_sub_refs)))

        if rec_tax_obj is not None:
            rt_r = s1.next_row()
            stage_rec_tax_rows.append(rt_r)
            if rec_tax_obj["basis"] == "stage_direct":
                rt_base = direct_expr
            elif rec_tax_obj["basis"] == "stage_total":
                rt_base = f"J{sub_r}"
            else:
                rt_base = _chunked_sum(running_sub_refs)
            rt_cached = float(rec_tax_obj["amount_target"])
            s1.add_row(
                [
                    ("n", st["order"], ST_TXT_CENTER),
                    ("us", rec_tax_obj["name"], ST_TXT),
                    ("s", "ض.ق.م مستردة معزولة" if is_rtl else "RECOVERABLE_VAT", ST_TXT_CENTER),
                    ("us", st["actor"], ST_TXT),
                    ("us", rec_tax_obj["basis"], ST_TXT_CENTER),
                    ("n", float(rec_tax_obj["pct"]), ST_IN_PCT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("s", "", ST_TXT),
                    ("f", (f"ROUND(({rt_base})*F{rt_r},2)", rt_cached), ST_F_DEC2),
                    ("s", "TRACKED_SEPARATELY", ST_TXT_CENTER),
                    ("s", "خارج التكلفة المباشرة" if is_rtl else "Isolated outside Direct Cost", ST_TXT),
                ],
                row_idx=rt_r,
            )

    net_total_row = s1.next_row()
    rec_total_row = s1.next_row()
    gross_total_row = s1.next_row()

    # Now write each stage subtotal row with exact share % referencing $J${net_total_row}
    net_boq_val = float(summ["net_unit_rate_ex_recoverable_tax"])
    for sub_r, st, sub_expr, cum_refs_here in stage_sub_meta:
        sub_val = float(st["stage_net_addition"])
        cum_val = float(st["cumulative_net_cost"])
        shr_val = (sub_val / net_boq_val) if net_boq_val > 0 else 0.0
        s1.add_row(
            [
                ("n", st["order"], ST_SUB_LBL),
                ("us", st["name"], ST_SUB_LBL),
                ("s", "إجمالي المرحلة" if is_rtl else "STAGE_SUBTOTAL", ST_SUB_LBL),
                ("us", st["actor"], ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("f", (f"IF($J${net_total_row}>0,J{sub_r}/$J${net_total_row},0)", shr_val), ST_SUB_PCT),
                ("f", (sub_expr, sub_val), ST_SUB_DEC2),
                ("f", (_chunked_sum(cum_refs_here), cum_val), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
            ],
            row_idx=sub_r,
            height=22.5,
        )

    wf_total_lbl = (
        "إجمالي التكلفة المباشرة الصافية لوحدة المقايسة"
        if is_rtl
        else "NET DIRECT COST PER BOQ UNIT"
    )
    share_refs = [f"I{sr}" for sr in stage_subtotal_rows]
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
            ("f", (_chunked_sum(share_refs), 1.0 if net_boq_val > 0 else 0.0), ST_TOT_PCT),
            ("f", (_chunked_sum(running_sub_refs), net_boq_val), ST_TOT_DEC2),
            ("f", (_chunked_sum(running_sub_refs), net_boq_val), ST_TOT_DEC2),
            ("s", summ["aace_class"], ST_TOT_LBL),
        ],
        row_idx=net_total_row,
        height=25.0,
    )

    rec_refs = [f"J{r}" for r in stage_rec_tax_rows]
    rec_val = float(summ["recoverable_tax_per_unit"])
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
            ("f", (_chunked_sum(rec_refs), rec_val), ST_F_DEC2),
            ("s", "", ST_TXT),
            ("s", "", ST_TXT),
        ],
        row_idx=rec_total_row,
    )

    engine_counts_emb_rec_in_gross = (
        not stage_rec_tax_rows
        and float(summ.get("embedded_recoverable_input_tax_per_unit") or 0.0) > 0.0
        and float(summ.get("gross_unit_rate_incl_tax") or 0.0) > net_boq_val
    )
    if engine_counts_emb_rec_in_gross and emb_rec_comp_exprs:
        gross_f = f"J{net_total_row}+{_chunked_sum(emb_rec_comp_exprs)}"
    else:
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
    )

    # Populate reserved Executive Summary rows at top of Sheet 1
    net_eng_val = float(summ.get("net_engineering_unit_rate", net_boq_val))
    aace_disp = wrap_ltr_math(summ["aace_class"]) if is_rtl else summ["aace_class"]
    s1.add_row(
        [
            (
                "s",
                f"التكلفة المباشرة الصافية للوحدة الهندسية (1 {eng_unit_disp})"
                if is_rtl
                else f"Net Direct Cost per Engineering Unit (1 {eng_unit_disp})",
                ST_TXT,
            ),
            ("f", (f"IF($G$4>0,ROUND(B{r_sum_net}/$G$4,2),B{r_sum_net})", net_eng_val), ST_F_DEC2),
            ("us", eng_rate_disp, ST_TXT_CENTER),
        ],
        row_idx=r_sum_eng,
    )
    s1.add_row(
        [
            (
                "s",
                "التكلفة المباشرة الصافية لوحدة المقايسة (بدون أرباح ومصاريف الجهة الطالبة والضريبة المستردة)"
                if is_rtl
                else "Net Direct Cost per BOQ Unit (Excl. Asker OH&P & Recoverable VAT)",
                ST_TOT_LBL,
            ),
            ("f", (f"J{net_total_row}", net_boq_val), ST_TOT_DEC2),
            ("us", boq_rate_disp, ST_TOT_LBL),
        ],
        row_idx=r_sum_net,
        height=24.0,
    )
    s1.add_row(
        [
            (
                "s",
                "إجمالي التكلفة المباشرة لكامل كمية المقايسة"
                if is_rtl
                else "Total Direct Cost for Full BOQ Quantity",
                ST_SUB_LBL,
            ),
            ("f", (f"ROUND(B{r_sum_net}*$C$4,2)", float(summ["total_project_net_cost"])), ST_SUB_DEC2),
            ("us", cur_disp, ST_SUB_LBL),
        ],
        row_idx=r_sum_tot_proj,
    )

    margin_refs = [f"J{r}" for r in stage_margin_rows]
    margins_val = float(summ["total_actor_margins_per_unit"])
    s1.add_row(
        [
            (
                "s",
                "هوامش الموردين ومقاولي الباطن المضمنة بالتكلفة"
                if is_rtl
                else "Upstream Supplier & Subcontractor Margins Included",
                ST_TXT,
            ),
            ("f", (_chunked_sum(margin_refs), margins_val), ST_F_DEC2),
            ("us", boq_rate_disp, ST_TXT_CENTER),
        ],
        row_idx=r_sum_margins,
    )

    non_rec_refs = [f"J{r}" for r in stage_non_rec_tax_rows]
    if emb_non_rec_comp_exprs:
        non_rec_refs.append(repr(round(float(summ.get("embedded_non_recoverable_input_tax_per_unit") or 0.0), 2)))
    non_rec_val = float(summ["non_recoverable_tax_per_unit"]) + float(
        summ.get("embedded_non_recoverable_input_tax_per_unit") or 0.0
    )
    s1.add_row(
        [
            (
                "s",
                "ضرائب غير مستردة محملة ضمن التكلفة المباشرة"
                if is_rtl
                else "Non-Recoverable Tax Included in Direct Cost",
                ST_TXT,
            ),
            ("f", (_chunked_sum(non_rec_refs), non_rec_val), ST_F_DEC2),
            ("us", boq_rate_disp, ST_TXT_CENTER),
        ],
        row_idx=r_sum_non_rec,
    )
    s1.add_row(
        [
            (
                "s",
                "ضريبة القيمة المضافة المستردة (معزولة خارج التكلفة المباشرة)"
                if is_rtl
                else "Recoverable VAT (Isolated Outside Direct Cost)",
                ST_TXT,
            ),
            ("f", (f"J{rec_total_row}", rec_val), ST_F_DEC2),
            ("us", boq_rate_disp, ST_TXT_CENTER),
        ],
        row_idx=r_sum_rec,
    )
    s1.add_row(
        [
            (
                "s",
                "إجمالي التدفق النقدي للوحدة (شامل الضريبة المستردة)"
                if is_rtl
                else "Total Cash Outlay per Unit (Incl. Recoverable VAT)",
                ST_SUB_LBL,
            ),
            ("f", (f"J{gross_total_row}", gross_val), ST_SUB_DEC2),
            ("us", boq_rate_disp, ST_SUB_LBL),
        ],
        row_idx=r_sum_gross,
    )

    low_mult = round(1.0 + float(summ["confidence_band_low_pct"]) / 100.0, 6)
    high_mult = round(1.0 + float(summ["confidence_band_high_pct"]) / 100.0, 6)
    s1.add_row(
        [
            (
                "s",
                "نطاق الثقة التقديري - الحد الأدنى"
                if is_rtl
                else "Estimate Confidence Band - Low Rate",
                ST_TXT,
            ),
            ("f", (f"ROUND(B{r_sum_net}*{low_mult},2)", float(summ["confidence_band_low_rate"])), ST_F_DEC2),
            ("us", f"{boq_rate_disp} ({aace_disp})", ST_TXT_CENTER),
        ],
        row_idx=r_sum_low,
    )
    s1.add_row(
        [
            (
                "s",
                "نطاق الثقة التقديري - الحد الأعلى"
                if is_rtl
                else "Estimate Confidence Band - High Rate",
                ST_TXT,
            ),
            ("f", (f"ROUND(B{r_sum_net}*{high_mult},2)", float(summ["confidence_band_high_rate"])), ST_F_DEC2),
            ("us", f"{boq_rate_disp} ({aace_disp})", ST_TXT_CENTER),
        ],
        row_idx=r_sum_high,
    )

    for rp, ps_item in pillar_reserved_rows:
        p_idx = int(ps_item["pillar"])
        p_boq = float(ps_item["amount_boq"])
        p_work = float(ps_item["amount_work"])
        p_shr = (p_boq / net_boq_val) if net_boq_val > 0 else 0.0
        p_sum_expr = _chunked_sum(pillar_cell_refs.get(p_idx) or [])
        s1.add_row(
            [
                ("us", _loc_txt(ps_item["title_ar"]) if is_rtl else ps_item["title_en"], ST_TXT),
                ("f", (f"IF($G$4>0,ROUND(C{rp}/$G$4,2),C{rp})", p_work), ST_F_DEC2),
                ("f", (p_sum_expr, p_boq), ST_F_DEC2),
                ("f", (f"IF($B${r_sum_net}>0,C{rp}/$B${r_sum_net},0)", p_shr), ST_F_PCT),
            ],
            row_idx=rp,
        )

    # Table E: Execution Method Comparison (Subcontractor vs In-House Direct Labor)
    exec_cmp = result.get("execution_comparison")
    if isinstance(exec_cmp, dict):
        s1.next_row()
        ec_hdr = (
            "خامساً: مقارنة أسلوب التنفيذ (مقاول باطن مصنعيات مقابل عمالة الشركة الذاتية)"
            if is_rtl
            else "Table E: Execution Method Comparison (Subcontractor vs. In-House Direct Labor)"
        )
        s1.add_row([("s", ec_hdr, ST_SECTION)] + [("s", "", ST_SECTION)] * 11, height=25.0)
        ec_th = (
            [
                "#",
                "سيناريو التنفيذ / عنصر المقارنة",
                "الأثر",
                "النطاق",
                "الوعاء",
                "النسبة %",
                f"التكلفة ({cur_disp}/{eng_unit_disp})",
                "",
                "الوفر %",
                f"التكلفة ({cur_disp}/{unit_disp})",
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
        s1.add_row([("s", h, ST_TH) for h in ec_th], height=25.0)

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
        wage_sum_expr = _chunked_sum(sub_wage_refs)
        removed_sum_expr = _chunked_sum(removed_refs)

        ins_pct_v = float(exec_cmp.get("direct_labor_social_insurance_pct", 0.0))
        ins_boq_v = float(exec_cmp.get("in_house_social_insurance_boq", 0.0))
        ins_work_v = float(exec_cmp.get("in_house_social_insurance_work", 0.0))
        ins_lbl_note = (
            _loc_txt(exec_cmp.get("direct_labor_social_insurance_label"))
            if exec_cmp.get("direct_labor_social_insurance_label")
            else ("نسبة قابلة للتعديل وفق قانون التأمينات المحلي" if is_rtl else "Editable permanent payroll social insurance %")
        )
        r_ins = s1.next_row()
        s1.add_row(
            [
                ("s", "E1", ST_TXT_CENTER),
                (
                    "s",
                    "تأمينات العمالة الدائمة للشركة (قابلة للتعديل في الخانة الزرقاء)"
                    if is_rtl
                    else "In-House Permanent Staff Social Insurance (Editable Blue %)",
                    ST_TXT,
                ),
                ("s", "إضافة ذاتية" if is_rtl else "IN_HOUSE_INS", ST_TXT_CENTER),
                ("s", "الأجور الأساسية (بدون السهرات والبدلات)" if is_rtl else "Base Crew Wages (Excl. OT & Allowances)", ST_TXT),
                ("s", "direct_wages", ST_TXT_CENTER),
                ("n", ins_pct_v, ST_IN_PCT),
                ("f", (f"IF($G$4>0,ROUND(J{r_ins}/$G$4,2),J{r_ins})", ins_work_v), ST_F_DEC2),
                ("s", "", ST_TXT),
                ("s", "", ST_TXT),
                ("f", (f"ROUND(({wage_sum_expr})*F{r_ins},2)", ins_boq_v), ST_F_DEC2),
                ("f", (f"ROUND(J{r_ins}*$C$4,2)", round(ins_boq_v * float(proj["analysis_quantity"]), 2)), ST_F_DEC2),
                ("us", ins_lbl_note, ST_TXT),
            ],
            row_idx=r_ins,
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
                ("f", (f"IF($G$4>0,ROUND(J{r_sub}/$G$4,2),J{r_sub})", sub_work_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
                ("n", 0.0, ST_SUB_PCT),
                ("f", (f"J{net_total_row}", sub_boq_v), ST_SUB_DEC2),
                ("f", (f"ROUND(J{r_sub}*$C$4,2)", sub_tot_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
            ],
            row_idx=r_sub,
        )

        inh_boq_v = float(exec_cmp.get("in_house_net_boq", net_boq_val))
        inh_work_v = float(exec_cmp.get("in_house_net_work", net_eng_val))
        inh_tot_v = float(exec_cmp.get("in_house_total_project", float(summ["total_project_net_cost"])))
        r_inh = s1.next_row()
        s1.add_row(
            [
                ("s", "E3", ST_SUB_LBL),
                ("s", "التنفيذ بعمالة الشركة الذاتية (بديل مقارن)" if is_rtl else "In-House Direct Labor (Alternative)", ST_SUB_LBL),
                ("s", "تنفيذ ذاتي" if is_rtl else "IN_HOUSE", ST_SUB_LBL),
                ("s", "بدون هامش وتمويل وتأمينات المقاولات" if is_rtl else "Excl. sub margin/financing/levies", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("s", "", ST_SUB_LBL),
                ("f", (f"IF($G$4>0,ROUND(J{r_inh}/$G$4,2),J{r_inh})", inh_work_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
                ("f", (f"IF(J{r_sub}>0,(J{r_sub}-J{r_inh})/J{r_sub},0)", float(exec_cmp.get("savings_pct", 0.0)) / 100.0), ST_SUB_PCT),
                ("f", (f"ROUND(J{net_total_row}-({removed_sum_expr})+J{r_ins},2)", inh_boq_v), ST_SUB_DEC2),
                ("f", (f"ROUND(J{r_inh}*$C$4,2)", inh_tot_v), ST_SUB_DEC2),
                ("s", "", ST_SUB_LBL),
            ],
            row_idx=r_inh,
        )

        sav_boq_v = float(exec_cmp.get("savings_boq", 0.0))
        sav_work_v = float(exec_cmp.get("savings_work", 0.0))
        sav_tot_v = float(exec_cmp.get("savings_total_project", 0.0))
        sav_pct_v = float(exec_cmp.get("savings_pct", 0.0)) / 100.0
        r_sav = s1.next_row()
        s1.add_row(
            [
                ("s", "E4", ST_TOT_LBL),
                ("s", "صافي الوفر / الفارق عند التنفيذ بعمالة الشركة الذاتية" if is_rtl else "Net Saving / Variance (In-House vs. Subcontractor)", ST_TOT_LBL),
                ("s", "الفارق الصافي" if is_rtl else "VARIANCE", ST_TOT_LBL),
                ("s", "", ST_TOT_LBL),
                ("s", "", ST_TOT_LBL),
                ("s", "", ST_TOT_LBL),
                ("f", (f"ROUND(G{r_sub}-G{r_inh},2)", sav_work_v), ST_TOT_DEC2),
                ("s", "", ST_TOT_LBL),
                ("f", (f"IF(J{r_sub}>0,(J{r_sub}-J{r_inh})/J{r_sub},0)", sav_pct_v), ST_TOT_PCT),
                ("f", (f"ROUND(J{r_sub}-J{r_inh},2)", sav_boq_v), ST_TOT_DEC2),
                ("f", (f"ROUND(K{r_sub}-K{r_inh},2)", sav_tot_v), ST_TOT_DEC2),
                ("s", "موجب = وفر بالتنفيذ الذاتي" if is_rtl else "Positive = In-House Saving", ST_TOT_LBL),
            ],
            row_idx=r_sav,
            height=24.0,
        )

    # Ensure Sheet 1 rows are sorted in strictly ascending order by row index for OOXML validity
    s1.rows.sort(key=lambda item: item[0])
    _append_sheet_attribution_row(s1, is_rtl)

    # -------------------------------------------------------------------------
    # STEP C: Build Sheet 3 (Sensitivity, Verification Gate & Sources)
    # -------------------------------------------------------------------------
    s3_widths = [38.0, 16.0, 16.0, 16.0, 16.0, 46.0]
    s3 = _SheetBuilder(s3_title, col_widths=s3_widths, is_rtl=is_rtl, freeze_row=0, footer_text=sheet_footer)
    s3_banner = (
        f"تحليل الحساسية وبوابة التدقيق الهندسي والمصادر: {_loc_txt(proj['item_name'])}"
        if is_rtl
        else f"Sensitivity, Verification Audit & Provenance Sources: {proj['item_name']}"
    )
    s3.add_row([("us", s3_banner, ST_BANNER)] + [("s", "", ST_BANNER)] * 5, height=30.0)
    s3.next_row()

    # 1. Verification Gate Checklist
    vgate = result.get("verification_gate") or {}
    if vgate.get("checks"):
        s3.add_row(
            [("s", "بوابة التدقيق والتحقق الهندسي الذاتي" if is_rtl else "Engineering Self-Audit & Verification Gate", ST_SECTION)]
            + [("s", "", ST_SECTION)] * 5,
            height=25.0,
        )
        s3.add_row(
            [
                ("s", "عنصر الفحص" if is_rtl else "Verification Check", ST_TH),
                ("s", "الحالة" if is_rtl else "Status", ST_TH),
                ("s", "التفاصيل" if is_rtl else "Audit Detail", ST_TH),
            ],
            height=25.0,
        )
        for chk in vgate["checks"]:
            passed = bool(chk["passed"])
            st_lbl = ("مطابق" if passed else "يحتاج مراجعة") if is_rtl else ("PASS" if passed else "REVIEW")
            s3.add_row(
                [
                    ("us", _loc_txt(chk["label_ar"]) if is_rtl else chk["label_en"], ST_TXT),
                    ("s", st_lbl, ST_TXT_CENTER),
                    ("us", _loc_txt(chk["detail_ar"]) if is_rtl else chk["detail_en"], ST_TXT),
                ]
            )
        s3.next_row()

    # 2. Independent Market Reality Triangulation
    if result.get("market_reconciliation"):
        mr = result["market_reconciliation"]
        s3.add_row(
            [("s", "المقارنة بنطاق السوق المرجعي المستقل" if is_rtl else "Independent Market Reality Triangulation", ST_SECTION)]
            + [("s", "", ST_SECTION)] * 5,
            height=25.0,
        )
        s3.add_row(
            [
                ("s", "المؤشر" if is_rtl else "Benchmark", ST_TH),
                ("s", "القيمة" if is_rtl else "Value", ST_TH),
                ("s", "الوحدة / الحالة" if is_rtl else "Unit / Status", ST_TH),
            ],
            height=25.0,
        )
        r_mlo = s3.add_row(
            [
                ("s", "الحد الأدنى لنطاق السوق" if is_rtl else "Market Reference Low", ST_TXT),
                ("n", float(mr["market_low"]), ST_IN_DEC2),
                ("us", boq_rate_disp, ST_TXT_CENTER),
            ]
        )
        r_mhi = s3.add_row(
            [
                ("s", "الحد الأعلى لنطاق السوق" if is_rtl else "Market Reference High", ST_TXT),
                ("n", float(mr["market_high"]), ST_IN_DEC2),
                ("us", boq_rate_disp, ST_TXT_CENTER),
            ]
        )
        net_link = f"{s1_q}!$B${r_sum_net}"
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
            ]
        )
        s3.next_row()

    # 2B. Quantity Breakpoints & Economies of Scale (25% / 100% / 250%)
    qty_bp = result.get("quantity_breakpoints") or {}
    bp_points = qty_bp.get("points") or []
    if bp_points:
        s3.add_row(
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
            height=25.0,
        )
        s3.add_row(
            [
                ("s", "نقطة الكمية" if is_rtl else "Volume Scenario", ST_TH),
                ("s", f"الكمية ({unit_disp})" if is_rtl else f"BOQ Qty ({unit})", ST_TH),
                ("s", f"سعر {eng_unit_disp} ({cur_disp})" if is_rtl else f"Rate / {eng_unit} ({cur})", ST_TH),
                ("s", f"سعر {unit_disp} ({cur_disp})" if is_rtl else f"Rate / {unit} ({cur})", ST_TH),
                ("s", f"الإجمالي ({cur_disp})" if is_rtl else f"Project Total ({cur})", ST_TH),
                ("s", "التغير % عن الكمية المعتمدة" if is_rtl else "Variance % vs. Baseline", ST_TH),
            ],
            height=25.0,
        )
        fixed_s1_expr = _chunked_sum(lump_sum_row_refs, prefix=f"{s1_q}!") if lump_sum_row_refs else "0"
        cascade_f = float(qty_bp.get("fixed_cascade_factor", 1.0))
        base_net_ref = f"{s1_q}!$B${r_sum_net}"
        qty_ref = f"{s1_q}!$C$4"
        conv_ref = f"{s1_q}!$G$4"
        for pt in bp_points:
            r_bp = s3.next_row()
            mult_v = float(pt["multiplier"])
            is_base_pt = abs(mult_v - 1.0) < 1e-9
            lbl_pt = pt["label_ar"] if is_rtl else pt["label_en"]
            st_lbl_p = ST_SUB_LBL if is_base_pt else ST_TXT
            st_num_p = ST_SUB_DEC2 if is_base_pt else ST_LINK_DEC2
            st_pct_p = ST_SUB_PCT if is_base_pt else ST_F_PCT
            q_f = f"ROUND({qty_ref}*{mult_v},2)"
            if is_base_pt or not lump_sum_row_refs:
                boq_f = base_net_ref
            else:
                inv_delta = round((1.0 / mult_v) - 1.0, 6)
                pt_cf = float(pt.get("cascade_factor", cascade_f))
                boq_f = f"ROUND({base_net_ref}+({fixed_s1_expr})*{pt_cf}*{inv_delta},2)"
            eng_f = f"IF({conv_ref}>0,ROUND(D{r_bp}/{conv_ref},2),D{r_bp})"
            tot_f = f"ROUND(B{r_bp}*D{r_bp},2)"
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
            )
        s3.next_row()

    # 3. Sensitivity Drivers
    s3.add_row(
        [("s", "محركات الحساسية وتأثير تغير الأسعار على التكلفة المباشرة" if is_rtl else "Top Sensitivity Drivers (Impact on Direct Cost)", ST_SECTION)]
        + [("s", "", ST_SECTION)] * 5,
        height=25.0,
    )
    pct_m10 = f"{wrap_ltr_math('-10%')} ({cur_disp})" if is_rtl else f"-10% ({cur})"
    pct_p10 = f"{wrap_ltr_math('+10%')} ({cur_disp})" if is_rtl else f"+10% ({cur})"
    pct_p20 = f"{wrap_ltr_math('+20%')} ({cur_disp})" if is_rtl else f"+20% ({cur})"
    s3.add_row(
        [
            ("s", "المحرك السعري" if is_rtl else "Cost Driver", ST_TH),
            ("s", "النوع" if is_rtl else "Type", ST_TH),
            ("s", pct_m10, ST_TH),
            ("s", pct_p10, ST_TH),
            ("s", pct_p20, ST_TH),
            ("s", "الأثر الهندسي" if is_rtl else "Impact Note", ST_TH),
        ],
        height=25.0,
    )
    for drv in result.get("sensitivity") or []:
        s3.add_row(
            [
                ("us", _loc_txt(drv["driver"]), ST_TXT),
                ("us", drv["driver_type"], ST_TXT_CENTER),
                ("n", float(drv["delta_minus_10_pct"]), ST_F_DEC2),
                ("n", float(drv["delta_plus_10_pct"]), ST_F_DEC2),
                ("n", float(drv["delta_plus_20_pct"]), ST_F_DEC2),
                ("s", "تأثير مباشر وتراكمي على تكلفة الوحدة" if is_rtl else "Direct and cascading unit-rate impact", ST_TXT),
            ]
        )

    # 4. Data Confidence Breakdown via live SUMIFS
    s3.next_row()
    s3.add_row(
        [("s", "توزيع موثوقية البيانات (SUMIFS)" if is_rtl else "Data Confidence Breakdown (SUMIFS)", ST_SECTION)]
        + [("s", "", ST_SECTION)] * 5,
        height=25.0,
    )
    s3.add_row(
        [
            ("s", "درجة الموثوقية" if is_rtl else "Confidence Tier", ST_TH),
            ("s", f"القيمة ({cur_disp})" if is_rtl else f"Amount ({cur})", ST_TH),
            ("s", "النسبة %" if is_rtl else "Share %", ST_TH),
        ],
        height=25.0,
    )
    min_conf_r = min(conf_cost_rows) if conf_cost_rows else 0
    max_conf_r = max(conf_cost_rows) if conf_cost_rows else 0
    conf_bk = result.get("confidence_breakdown") or {}
    for tier, tier_meta in conf_bk.items():
        r_t = s3.next_row()
        t_amt = float(tier_meta.get("amount_target", tier_meta.get("amount", 0.0)) if isinstance(tier_meta, dict) else 0.0)
        t_shr = float(tier_meta.get("share_pct", 0.0) if isinstance(tier_meta, dict) else 0.0) / 100.0
        if min_conf_r > 0 and max_conf_r >= min_conf_r:
            amt_f = (
                f"SUMIFS({s1_q}!$J${min_conf_r}:$J${max_conf_r},"
                f"{s1_q}!$K${min_conf_r}:$K${max_conf_r},A{r_t})"
            )
            shr_f = f"IF({s1_q}!$B${r_sum_net}>0,B{r_t}/{s1_q}!$B${r_sum_net},0)"
        else:
            amt_f = "0"
            shr_f = "0"
        s3.add_row(
            [
                ("us", tier, ST_TXT),
                ("f", (amt_f, t_amt), ST_LINK_DEC2),
                ("f", (shr_f, t_shr), ST_F_PCT),
            ],
            row_idx=r_t,
        )

    # 5. Sources & Provenance Ledger
    s3.next_row()
    s3.add_row(
        [("s", "سجل المصادر والمراجع السعرية" if is_rtl else "Sources & Provenance Ledger", ST_SECTION)]
        + [("s", "", ST_SECTION)] * 5,
        height=25.0,
    )
    s3.add_row(
        [
            ("s", "البند / المدخل" if is_rtl else "Stage / Input", ST_TH),
            ("s", "درجة الموثوقية" if is_rtl else "Confidence", ST_TH),
            ("s", "التاريخ" if is_rtl else "Date", ST_TH),
            ("s", "رابط المصدر المرجعي" if is_rtl else "Source URL / Reference", ST_TH),
        ],
        height=25.0,
    )
    for src in result.get("sources_ledger") or []:
        as_of_val = src.get("as_of")
        url_val = src.get("source_url")
        s3.add_row(
            [
                ("us", _loc_txt(src["item"]), ST_TXT),
                ("us", src["confidence"], ST_TXT_CENTER),
                ("us", as_of_val, ST_TXT_CENTER) if as_of_val else ("s", "-", ST_TXT_CENTER),
                ("us", url_val, ST_TXT) if url_val else ("s", "مرجع هندسي" if is_rtl else "Engineering input", ST_TXT),
            ]
        )

    _append_sheet_attribution_row(s3, is_rtl)

    # -------------------------------------------------------------------------
    # STEP D: Build veryHidden Provenance & Copyright Audit Sheet
    # -------------------------------------------------------------------------
    generated_at_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    s_audit = _SheetBuilder(
        "_CostAnatomy_Audit",
        col_widths=[34.0, 76.0],
        is_rtl=is_rtl,
        freeze_row=0,
        state="veryHidden",
    )
    s_audit.add_row(
        [("s", f"{TOOL_LABEL} Provenance & Copyright Audit", ST_BANNER), ("s", "", ST_BANNER)],
        height=26.0,
    )
    s_audit.add_row([("s", "Property", ST_TH), ("s", "Value", ST_TH)], height=22.0)
    _audit_localized_keys = frozenset({"item_name", "asker_role", "location"})
    for k, v in build_audit_sheet_rows(result, generated_at_utc=generated_at_utc):
        # Neutralize formula triggers on every audit value with 'us' (plus RTL cleanup on prose fields)
        val = _loc_txt(v) if k in _audit_localized_keys else v
        s_audit.add_row([("s", k, ST_TXT), ("us", val, ST_TXT)], height=20.0)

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
    )
    return out
