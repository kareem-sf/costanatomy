"""Mathematical Accuracy, Triple-Surface Execution Parity (Python == OOXML/LibreOffice Calc == Node.js V8)
across All Shipped Examples & 36 Multi-Market Reference Cost Graphs, and Adversarial Security/Fuzzing
Evaluation Suite for CostAnatomy v0.0.1 (100% Python 3 Standard Library, zero external packages).
"""

from __future__ import annotations

import copy
import json
import math
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from costanatomy.engine import ValidationError, analyze_cost_graph  # noqa: E402
from costanatomy.export_html import export_to_html  # noqa: E402
from costanatomy.export_xlsx import export_to_xlsx  # noqa: E402


REFERENCES_DIR = REPO_ROOT / "benchmarks" / "references"
EXAMPLES_DIR = REPO_ROOT / "examples"

HAS_LIBREOFFICE = shutil.which("libreoffice") is not None
HAS_NODEJS = shutil.which("node") is not None

_CELL_REF_RE = re.compile(r"^(?:(?:'((?:[^']|'')+)'|([A-Za-z0-9_]+))!)?\$?([A-Z]{1,3})\$?(\d+)$")
_COL_ROW_RE = re.compile(r"^([A-Z]{1,3})(\d+)$")


def _col_to_idx(col_str: str) -> int:
    """Convert 1-based Excel column letters ('A' -> 0, 'Z' -> 25, 'AA' -> 26) to 0-based index."""
    val = 0
    for ch in col_str:
        val = val * 26 + (ord(ch) - ord("A") + 1)
    return val - 1


def _excel_round_half_away(val: float, digits: int) -> float:
    d = Decimal(f"{val:.15g}")
    q = Decimal("1").scaleb(-int(digits))
    return float(d.quantize(q, rounding=ROUND_HALF_UP))


class _ExcelFormulaEvaluator:
    """Pure-stdlib recursive-descent evaluator for live OOXML <f> formulas across worksheets."""

    def __init__(self, raw_sheets: dict[str, dict[tuple[int, int], dict[str, Any]]]) -> None:
        self.raw_sheets = raw_sheets
        self.cache: dict[tuple[str, int, int], Any] = {}
        self.visiting: set[tuple[str, int, int]] = set()

    def get_cell(self, sheet: str, row0: int, col0: int) -> Any:
        key = (sheet, row0, col0)
        if key in self.cache:
            return self.cache[key]
        cell = self.raw_sheets.get(sheet, {}).get((row0, col0))
        if cell is None:
            return 0.0
        formula = cell.get("f")
        if formula is not None:
            if key in self.visiting:
                raise AssertionError(f"Circular Excel formula reference at {sheet}!R{row0+1}C{col0+1}")
            self.visiting.add(key)
            val = self.eval_formula(sheet, formula)
            self.visiting.remove(key)
            self.cache[key] = val
            return val
        val = cell.get("v")
        self.cache[key] = val
        return val

    def eval_formula(self, current_sheet: str, expr: str) -> Any:
        tokens = self._tokenize(expr.lstrip("="))
        pos = 0

        def peek() -> tuple[str, str] | None:
            return tokens[pos] if pos < len(tokens) else None

        def consume(expected_val: str | None = None) -> tuple[str, str]:
            nonlocal pos
            tok = tokens[pos]
            if expected_val is not None and tok[1] != expected_val:
                raise AssertionError(f"Expected '{expected_val}' in formula '{expr}', got {tok}")
            pos += 1
            return tok

        def parse_comparison() -> Any:
            left = parse_additive()
            while peek() and peek()[0] == "CMP":  # type: ignore[index]
                op = consume()[1]
                right = parse_additive()
                if op == "=":
                    left = left == right
                elif op == "<>":
                    left = left != right
                elif op == "<":
                    left = float(left) < float(right)
                elif op == "<=":
                    left = float(left) <= float(right)
                elif op == ">":
                    left = float(left) > float(right)
                elif op == ">=":
                    left = float(left) >= float(right)
            return left

        def parse_additive() -> Any:
            left = parse_multiplicative()
            while peek() and peek()[0] == "OP" and peek()[1] in ("+", "-"):  # type: ignore[index]
                op = consume()[1]
                right = parse_multiplicative()
                left = (float(left) + float(right)) if op == "+" else (float(left) - float(right))
            return left

        def parse_multiplicative() -> Any:
            left = parse_unary()
            while peek() and peek()[0] == "OP" and peek()[1] in ("*", "/"):  # type: ignore[index]
                op = consume()[1]
                right = parse_unary()
                left = (float(left) * float(right)) if op == "*" else (float(left) / float(right))
            return left

        def parse_unary() -> Any:
            if peek() and peek()[0] == "OP" and peek()[1] in ("+", "-"):  # type: ignore[index]
                op = consume()[1]
                val = float(parse_unary())
                return -val if op == "-" else val
            return parse_primary()

        def resolve_ref_coords(ref_tok: str) -> tuple[str, int, int]:
            m = _CELL_REF_RE.match(ref_tok)
            if not m:
                raise AssertionError(f"Unrecognized Excel cell ref '{ref_tok}' in '{expr}'")
            q_sheet, u_sheet, col_s, row_s = m.groups()
            target_sheet = q_sheet.replace("''", "'") if q_sheet else (u_sheet or current_sheet)
            return target_sheet, int(row_s) - 1, _col_to_idx(col_s)

        def expand_range_any(start_ref: str, end_ref: str) -> list[Any]:
            sh1, r1, c1 = resolve_ref_coords(start_ref)
            sh2, r2, c2 = resolve_ref_coords(
                end_ref if "!" in end_ref else (f"'{sh1}'!{end_ref}" if sh1 != current_sheet else end_ref)
            )
            vals: list[Any] = []
            for rr in range(min(r1, r2), max(r1, r2) + 1):
                for cc in range(min(c1, c2), max(c1, c2) + 1):
                    vals.append(self.get_cell(sh1, rr, cc))
            return vals

        def expand_range_values(start_ref: str, end_ref: str) -> list[float]:
            sh1, r1, c1 = resolve_ref_coords(start_ref)
            sh2, r2, c2 = resolve_ref_coords(
                end_ref if "!" in end_ref else (f"'{sh1}'!{end_ref}" if sh1 != current_sheet else end_ref)
            )
            sh_cells = self.raw_sheets.get(sh1, {})
            out_nums: list[float] = []
            for rr in range(min(r1, r2), max(r1, r2) + 1):
                for cc in range(min(c1, c2), max(c1, c2) + 1):
                    if (rr, cc) not in sh_cells:
                        continue
                    v = self.get_cell(sh1, rr, cc)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        out_nums.append(float(v))
            return out_nums

        def match_excel_criteria(cell_val: Any, crit: Any) -> bool:
            c_norm = "" if cell_val is None else cell_val
            if isinstance(crit, str):
                for op in ("<>", "<=", ">=", "=", "<", ">"):
                    if crit.startswith(op):
                        rhs = crit[len(op) :]
                        if op == "<>":
                            return str(c_norm).lower() != rhs.lower()
                        if op == "=":
                            return str(c_norm).lower() == rhs.lower()
                        try:
                            lv, rv = float(c_norm), float(rhs)
                        except (TypeError, ValueError):
                            return False
                        return (
                            (lv <= rv)
                            if op == "<="
                            else ((lv >= rv) if op == ">=" else ((lv < rv) if op == "<" else (lv > rv)))
                        )
                return str(c_norm).lower() == crit.lower()
            if isinstance(crit, (int, float)) and not isinstance(crit, bool):
                try:
                    return abs(float(c_norm) - float(crit)) <= 1e-12
                except (TypeError, ValueError):
                    return False
            return c_norm == crit

        def parse_arg_or_range(preserve_any: bool = False) -> Any:
            if (
                peek()
                and peek()[0] == "REF"  # type: ignore[index]
                and pos + 2 < len(tokens)
                and tokens[pos + 1][1] == ":"
                and tokens[pos + 2][0] == "REF"
            ):
                r_start = consume()[1]
                consume(":")
                r_end = consume()[1]
                return expand_range_any(r_start, r_end) if preserve_any else expand_range_values(r_start, r_end)
            return parse_comparison()

        def parse_func_call(fn_name: str) -> Any:
            fn = fn_name.upper()
            consume("(")
            if fn == "IF":
                cond = bool(parse_comparison())
                consume(",")
                if cond:
                    res = parse_comparison()
                    if peek() and peek()[1] == ",":  # type: ignore[index]
                        consume(",")
                        _skip_expr()
                    consume(")")
                    return res
                _skip_expr()
                if peek() and peek()[1] == ",":  # type: ignore[index]
                    consume(",")
                    res = parse_comparison()
                else:
                    res = False
                consume(")")
                return res

            if fn in ("SUMIFS", "SUMIF"):
                raw_args: list[Any] = []
                while True:
                    raw_args.append(parse_arg_or_range(preserve_any=True))
                    if peek() and peek()[1] == ",":  # type: ignore[index]
                        consume(",")
                    else:
                        break
                consume(")")
                if fn == "SUMIF":
                    crit_range, crit = raw_args[0], raw_args[1]
                    sum_range = raw_args[2] if len(raw_args) > 2 else crit_range
                    pairs = [(crit_range, crit)]
                else:
                    sum_range = raw_args[0]
                    pairs = [(raw_args[k], raw_args[k + 1]) for k in range(1, len(raw_args), 2)]
                total = 0.0
                for idx_r, sv in enumerate(sum_range):
                    if isinstance(sv, (int, float)) and not isinstance(sv, bool):
                        if all(match_excel_criteria(cr[idx_r], cv) for cr, cv in pairs):
                            total += float(sv)
                return total

            nums: list[Any] = []
            if peek() and peek()[1] != ")":  # type: ignore[index]
                while True:
                    v = parse_arg_or_range(preserve_any=False)
                    if isinstance(v, list):
                        nums.extend(v)
                    else:
                        nums.append(v)
                    if peek() and peek()[1] == ",":  # type: ignore[index]
                        consume(",")
                    else:
                        break
            consume(")")
            if fn == "SUM":
                return sum(float(x) for x in nums if isinstance(x, (int, float)) and not isinstance(x, bool))
            if fn == "AVERAGE":
                valid_nums = [float(x) for x in nums if isinstance(x, (int, float)) and not isinstance(x, bool)]
                if not valid_nums:
                    raise AssertionError(f"Excel AVERAGE() on empty numeric set in '{expr}'")
                return sum(valid_nums) / float(len(valid_nums))
            if fn == "COUNT":
                return float(sum(1 for x in nums if isinstance(x, (int, float)) and not isinstance(x, bool)))
            if fn == "ROUND":
                return _excel_round_half_away(float(nums[0]), int(float(nums[1])))
            if fn == "MIN":
                return min(float(x) for x in nums if isinstance(x, (int, float)) and not isinstance(x, bool))
            if fn == "MAX":
                return max(float(x) for x in nums if isinstance(x, (int, float)) and not isinstance(x, bool))
            if fn == "ABS":
                return abs(float(nums[0]))
            if fn == "AND":
                return all(bool(x) for x in nums)
            if fn == "OR":
                return any(bool(x) for x in nums)
            if fn == "NOT":
                return not bool(nums[0])
            if fn == "NA":
                raise AssertionError(f"Excel NA() triggered in formula '{expr}'")
            raise AssertionError(f"Unsupported Excel function '{fn}' in '{expr}'")

        def _skip_expr() -> None:
            nonlocal pos
            depth = 0
            while pos < len(tokens):
                t_val = tokens[pos][1]
                if t_val == "(":
                    depth += 1
                elif t_val == ")":
                    if depth == 0:
                        return
                    depth -= 1
                elif t_val == "," and depth == 0:
                    return
                pos += 1

        def parse_primary() -> Any:
            tok = peek()
            if tok is None:
                raise AssertionError(f"Unexpected end of Excel formula '{expr}'")
            kind, val = tok
            if kind == "PAREN" and val == "(":
                consume("(")
                inner = parse_comparison()
                consume(")")
                return inner
            if kind == "NUM":
                consume()
                return float(val)
            if kind == "STR":
                consume()
                return val
            if kind == "BOOL":
                consume()
                return val.upper() == "TRUE"
            if kind == "FUNC":
                consume()
                return parse_func_call(val)
            if kind == "REF":
                consume()
                sh, rr, cc = resolve_ref_coords(val)
                cell_val = self.get_cell(sh, rr, cc)
                return 0.0 if cell_val is None else cell_val
            raise AssertionError(f"Unexpected token {tok} in Excel formula '{expr}'")

        out = parse_comparison()
        if pos != len(tokens):
            raise AssertionError(f"Unparsed trailing tokens {tokens[pos:]} in formula '{expr}'")
        return out

    @staticmethod
    def _tokenize(s: str) -> list[tuple[str, str]]:
        tokens: list[tuple[str, str]] = []
        i = 0
        n = len(s)
        while i < n:
            ch = s[i]
            if ch.isspace():
                i += 1
                continue
            if ch in ("(", ")"):
                tokens.append(("PAREN", ch))
                i += 1
                continue
            if ch in (",", ":"):
                tokens.append(("SEP", ch))
                i += 1
                continue
            if s[i : i + 2] in ("<>", "<=", ">="):
                tokens.append(("CMP", s[i : i + 2]))
                i += 2
                continue
            if ch in ("=", "<", ">"):
                tokens.append(("CMP", ch))
                i += 1
                continue
            if ch in ("+", "-", "*", "/"):
                tokens.append(("OP", ch))
                i += 1
                continue
            if ch == '"':
                j = i + 1
                buf: list[str] = []
                while j < n:
                    if s[j] == '"' and j + 1 < n and s[j + 1] == '"':
                        buf.append('"')
                        j += 2
                    elif s[j] == '"':
                        j += 1
                        break
                    else:
                        buf.append(s[j])
                        j += 1
                tokens.append(("STR", "".join(buf)))
                i = j
                continue
            if ch == "'":
                j = i + 1
                while j < n:
                    if s[j] == "'" and j + 1 < n and s[j + 1] == "'":
                        j += 2
                    elif s[j] == "'":
                        j += 1
                        break
                    else:
                        j += 1
                if j < n and s[j] == "!":
                    j += 1
                    while j < n and (s[j].isalnum() or s[j] == "$"):
                        j += 1
                    tokens.append(("REF", s[i:j]))
                    i = j
                    continue
                raise AssertionError(f"Malformed sheet quote in formula '{s}'")
            num_m = re.match(r"^\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", s[i:])
            if num_m:
                tokens.append(("NUM", num_m.group(0)))
                i += len(num_m.group(0))
                continue
            id_m = re.match(r"^[A-Za-z0-9_$]+(?:![$A-Za-z0-9]+)?", s[i:])
            if id_m:
                ident = id_m.group(0)
                i += len(ident)
                k = i
                while k < n and s[k].isspace():
                    k += 1
                if k < n and s[k] == "(":
                    tokens.append(("FUNC", ident))
                elif ident.upper() in ("TRUE", "FALSE"):
                    tokens.append(("BOOL", ident.upper()))
                else:
                    tokens.append(("REF", ident))
                continue
            raise AssertionError(f"Unexpected character '{ch}' in Excel formula '{s}'")
        return tokens


def _read_xlsx_workbook_stdlib(
    xlsx_path: Path,
    evaluate_formulas: bool = False,
) -> dict[str, list[list[Any]]]:
    """Validate OOXML ZIP, XML 1.0 well-formedness, styles.xml defaults, and extract worksheet grids via stdlib."""
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            raise AssertionError(f"Corrupt ZIP entry '{bad_member}' in {xlsx_path}")

        names = set(zf.namelist())
        for req in ("[Content_Types].xml", "xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/styles.xml"):
            if req not in names:
                raise AssertionError(f"Missing required OOXML part '{req}' in {xlsx_path}")

        xml_roots: dict[str, ET.Element] = {}
        for member in names:
            if member.endswith(".xml") or member.endswith(".rels"):
                xml_roots[member] = ET.fromstring(zf.read(member))

        styles_root = xml_roots["xl/styles.xml"]
        for section, child_tag in (("fonts", "font"), ("fills", "fill"), ("borders", "border"), ("cellXfs", "xf")):
            sec_el = styles_root.find(f".//{{*}}{section}")
            if sec_el is None or len(sec_el.findall(f"{{*}}{child_tag}")) == 0:
                raise AssertionError(f"Stylesheet missing default <{section}>/<{child_tag}> in {xlsx_path}")

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in xml_roots:
            ss_root = xml_roots["xl/sharedStrings.xml"]
            for si in ss_root.findall("{*}si"):
                shared_strings.append("".join(t.text or "" for t in si.findall(".//{*}t")))

        rels_map: dict[str, str] = {}
        for rel in xml_roots["xl/_rels/workbook.xml.rels"].findall("{*}Relationship"):
            rid = rel.attrib.get("Id", "")
            target = rel.attrib.get("Target", "").lstrip("/")
            if not target.startswith("xl/"):
                target = f"xl/{target}"
            rels_map[rid] = target

        sheet_order: list[tuple[str, str]] = []
        for sh_el in xml_roots["xl/workbook.xml"].findall(".//{*}sheets/{*}sheet"):
            sh_name = sh_el.attrib["name"]
            rid = next((v for k, v in sh_el.attrib.items() if k.endswith("}id") or k == "r:id"), "")
            sheet_order.append((sh_name, rels_map[rid]))

        raw_sheets: dict[str, dict[tuple[int, int], dict[str, Any]]] = {}
        sheet_dims: dict[str, tuple[int, int]] = {}
        for sh_name, member_path in sheet_order:
            ws_root = xml_roots[member_path]
            cells: dict[tuple[int, int], dict[str, Any]] = {}
            max_r = -1
            max_c = -1
            next_r = 0
            for row_el in ws_root.findall(".//{*}sheetData/{*}row"):
                r_attr = row_el.attrib.get("r")
                r_idx = (int(r_attr) - 1) if r_attr else next_r
                next_r = r_idx + 1
                next_c = 0
                for c_el in row_el.findall("{*}c"):
                    ref_attr = c_el.attrib.get("r", "")
                    m_cr = _COL_ROW_RE.match(ref_attr)
                    if m_cr:
                        c_idx = _col_to_idx(m_cr.group(1))
                        r_idx = int(m_cr.group(2)) - 1
                    else:
                        c_idx = next_c
                    next_c = c_idx + 1
                    max_r = max(max_r, r_idx)
                    max_c = max(max_c, c_idx)

                    c_type = c_el.attrib.get("t", "")
                    f_el = c_el.find("{*}f")
                    v_el = c_el.find("{*}v")
                    is_el = c_el.find("{*}is")
                    f_txt = f_el.text if (f_el is not None and f_el.text is not None) else None

                    val: Any = None
                    if c_type == "inlineStr":
                        val = "".join(t.text or "" for t in is_el.findall(".//{*}t")) if is_el is not None else ""
                    elif c_type == "s":
                        val = shared_strings[int(v_el.text)] if (v_el is not None and v_el.text is not None) else ""
                    elif c_type == "str":
                        val = (v_el.text or "") if v_el is not None else ""
                    elif c_type == "b":
                        val = (v_el.text == "1") if v_el is not None else False
                    elif c_type == "e":
                        raise AssertionError(f"Excel formula error '{v_el.text if v_el is not None else 'ERR'}' at {sh_name}!{ref_attr}")
                    elif v_el is not None and v_el.text is not None:
                        num = float(v_el.text)
                        if not math.isfinite(num):
                            raise AssertionError(f"Non-finite numeric cell '{v_el.text}' at {sh_name}!{ref_attr}")
                        val = num

                    cells[(r_idx, c_idx)] = {"v": val, "f": f_txt if evaluate_formulas else None}
            raw_sheets[sh_name] = cells
            sheet_dims[sh_name] = (max_r + 1, max_c + 1)

    evaluator = _ExcelFormulaEvaluator(raw_sheets) if evaluate_formulas else None
    out_grids: dict[str, list[list[Any]]] = {}
    for sh_name, _ in sheet_order:
        nrows, ncols = sheet_dims[sh_name]
        grid: list[list[Any]] = []
        for rr in range(nrows):
            row_vals: list[Any] = []
            for cc in range(max(ncols, 4)):
                cell_meta = raw_sheets[sh_name].get((rr, cc))
                if cell_meta is None:
                    val = None
                elif evaluator is not None:
                    val = evaluator.get_cell(sh_name, rr, cc)
                else:
                    val = cell_meta["v"]
                row_vals.append(val)
            grid.append(row_vals)
        out_grids[sh_name] = grid
    return out_grids


def _extract_summary_metrics(sheets: dict[str, list[list[Any]]]) -> dict[str, Any]:
    s1_name = next(
        (n for n in ("Rate Build-Up", "بطاقة بناء السعر", "Summary & Waterfall") if n in sheets),
        None,
    )
    if s1_name is None:
        raise AssertionError(f"Missing primary build-up sheet; found {list(sheets.keys())}")
    s1 = sheets[s1_name]
    metrics: dict[str, Any] = {}
    stage_subtotals: list[float] = []
    in_waterfall = False
    wf_val_col = 9

    net_labels = {
        "Net Direct Cost per BOQ Unit (Excl. Asker OH&P & Recoverable VAT)",
        "التكلفة المباشرة الصافية لوحدة المقايسة (بدون أرباح ومصاريف الجهة الطالبة والضريبة المستردة)",
        "Direct Cost to Asker (Excl. Asker OH&P & Recoverable Tax)",
    }
    rec_labels = {
        "Recoverable VAT (Isolated Outside Direct Cost)",
        "ضريبة القيمة المضافة المستردة (معزولة خارج التكلفة المباشرة)",
        "Recoverable Tax (VAT)",
    }
    gross_labels = {
        "Total Cash Outlay per Unit (Incl. Recoverable VAT)",
        "إجمالي التدفق النقدي للوحدة (شامل الضريبة المستردة)",
        "Cash Outlay Incl. Recoverable Tax (Footnote)",
    }
    margin_labels = {
        "Upstream Supplier & Subcontractor Margins Included",
        "هوامش الموردين ومقاولي الباطن المضمنة بالتكلفة",
        "Upstream Actor Margins Embedded in Direct Cost",
    }
    low_labels = {
        "Estimate Confidence Band - Low Rate",
        "نطاق الثقة التقديري - الحد الأدنى",
    }
    high_labels = {
        "Estimate Confidence Band - High Rate",
        "نطاق الثقة التقديري - الحد الأعلى",
    }
    wf_headers = {("Stage #", "Stage"), ("رقم المرحلة", "المرحلة")}
    wf_totals = {"NET DIRECT COST PER BOQ UNIT", "إجمالي التكلفة المباشرة الصافية لوحدة المقايسة", "DIRECT COST TO ASKER"}

    for row in s1:
        c0 = row[0]
        c1 = row[1] if len(row) > 1 else None
        c2 = row[2] if len(row) > 2 else None
        val_summary = c2 if isinstance(c2, (int, float)) and not isinstance(c2, bool) else c1
        if c0 in net_labels and "net_rate" not in metrics:
            metrics["net_rate"] = float(val_summary)
        elif c0 in rec_labels and "rec_tax" not in metrics:
            metrics["rec_tax"] = float(val_summary)
        elif c0 in gross_labels and "gross_rate" not in metrics:
            metrics["gross_rate"] = float(val_summary)
        elif c0 in margin_labels and "margins" not in metrics:
            metrics["margins"] = float(val_summary)
        elif c0 in low_labels and "low_rate" not in metrics:
            metrics["low_rate"] = float(val_summary)
        elif c0 in high_labels and "high_rate" not in metrics:
            metrics["high_rate"] = float(val_summary)
        elif (c0, c1) in wf_headers:
            in_waterfall = True
            wf_val_col = 9 if len(row) > 9 and row[9] is not None else 3
            continue
        elif in_waterfall:
            wval = row[wf_val_col] if len(row) > wf_val_col else None
            if c1 in wf_totals:
                metrics["waterfall_total"] = float(wval)
                in_waterfall = False
            elif (isinstance(c0, (int, float)) and not isinstance(c0, bool)) or (
                isinstance(c0, str) and c0.strip().isdigit()
            ):
                if isinstance(c2, str) and c2 in ("STAGE_SUBTOTAL", "إجمالي المرحلة"):
                    stage_subtotals.append(float(wval))
                elif wf_val_col == 3 and wval is not None:
                    stage_subtotals.append(float(wval))

    for req_key in ("net_rate", "rec_tax", "gross_rate", "margins", "low_rate", "high_rate", "waterfall_total"):
        if req_key not in metrics:
            raise AssertionError(f"Missing metric '{req_key}' in '{s1_name}' sheet; got {list(metrics.keys())}")
    metrics["stage_subtotals"] = stage_subtotals
    return metrics


def _eval_xlsx_via_stdlib_formulas(xlsx_path: Path) -> dict[str, Any]:
    """Validate OOXML structure/styles and evaluate all live <f> formulas in pure Python 3 stdlib."""
    sheets = _read_xlsx_workbook_stdlib(xlsx_path, evaluate_formulas=True)
    return _extract_summary_metrics(sheets)


def _eval_xlsx_via_libreoffice(xlsx_path: Path, work_dir: Path) -> dict[str, Any]:
    """Recalculate all live OOXML formulas via headless LibreOffice Calc (when installed) or stdlib OOXML formula engine."""
    stdlib_metrics = _eval_xlsx_via_stdlib_formulas(xlsx_path)
    if not HAS_LIBREOFFICE:
        return stdlib_metrics

    lo_profile = (work_dir / "lo_profile").resolve()
    out_dir = (work_dir / "lo_out").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    profile_uri = lo_profile.as_uri()
    cmd1 = [
        "libreoffice",
        "--headless",
        f"-env:UserInstallation={profile_uri}",
        "--convert-to",
        "ods",
        "--outdir",
        str(out_dir),
        str(xlsx_path.resolve()),
    ]
    subprocess.run(cmd1, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    ods_file = out_dir / (xlsx_path.stem + ".ods")
    cmd2 = [
        "libreoffice",
        "--headless",
        f"-env:UserInstallation={profile_uri}",
        "--convert-to",
        "xlsx",
        "--outdir",
        str(out_dir),
        str(ods_file),
    ]
    subprocess.run(cmd2, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
    eval_xlsx = out_dir / xlsx_path.name
    lo_sheets = _read_xlsx_workbook_stdlib(eval_xlsx, evaluate_formulas=False)
    return _extract_summary_metrics(lo_sheets)


def _eval_html_via_nodejs(html_path: Path) -> dict[str, Any]:
    """Extract embedded JS runtime from generated .html and execute it in real Node.js V8."""
    if not HAS_NODEJS:
        raise unittest.SkipTest("node binary not installed in PATH")
    html_txt = html_path.read_text(encoding="utf-8")
    m = re.search(r'<script id="costanatomy-runtime">(.*?)</script>', html_txt, flags=re.DOTALL)
    if not m:
        raise AssertionError("Missing <script id='costanatomy-runtime'> in generated HTML.")
    js_code = m.group(1)

    harness = (
        js_code
        + """
const baseline = computeGraphState(BASE_DATA);
const renderedNames = BASE_DATA.stages.flatMap(st => [
  escHtml(st.name),
  escHtml(st.actor),
  ...st.components.map(c => escHtml(c.name))
]);
const mutated = JSON.parse(JSON.stringify(BASE_DATA));
if (mutated.stages.length > 0 && mutated.stages[0].components.length > 0) {
  mutated.stages[0].components[0].unit_cost_native *= 2.0;
}
const afterEdit = computeGraphState(mutated);
console.log(JSON.stringify({ baseline, renderedNames, afterEdit }));
"""
    )
    proc = subprocess.run(
        ["node", "-"],
        input=harness,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=15,
    )
    return json.loads(proc.stdout)


class ExtremeAccuracyAndDefectEvals(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.example_files = sorted(EXAMPLES_DIR.glob("*.json")) if EXAMPLES_DIR.is_dir() else []
        cls.reference_files = sorted(REFERENCES_DIR.glob("*.json")) if REFERENCES_DIR.is_dir() else []
        cls.all_graphs = [*cls.example_files, *cls.reference_files]

    def test_suite_a_closed_form_math_proofs_and_tax_discount_normalization(self) -> None:
        # 1. 4-stage compounding marble scrap: 1 / (0.75 * 0.72 * 0.96 * 0.95)
        marble = {
            "project": {"item_name": "Bookmatched Marble", "item_unit": "m2", "target_currency": "AED"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Quarry & Waterjet Nesting",
                    "actor": "Stone Mill",
                    "components": [
                        {
                            "id": "slab",
                            "name": "Prime Block",
                            "quantity_per_unit": 1.0,
                            "unit": "m2",
                            "unit_cost": 165.0,
                            "losses_pct": [0.25, 0.28, 0.04, 0.05],
                            "loss_mode": "compounding",
                        }
                    ],
                }
            ],
        }
        res_comp = analyze_cost_graph(marble, include_sensitivity=False)
        mult_comp = res_comp["stages"][0]["components"][0]["loss_multiplier"]
        expected_mult = float(Decimal("1") / (Decimal("0.75") * Decimal("0.72") * Decimal("0.96") * Decimal("0.95")))
        self.assertAlmostEqual(mult_comp, expected_mult, places=9)

        # 2. List price discount + embedded 14% recoverable VAT normalization: 1,070.46 * 0.98 / 1.14 / 0.96 = 958.56
        cable = {
            "project": {"item_name": "LV Copper Feeder", "item_unit": "m", "target_currency": "EGP"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Cable Supply",
                    "actor": "Authorized Distributor",
                    "components": [
                        {
                            "id": "cu_4x25",
                            "name": "4x25mm2 Cu Cable",
                            "quantity_per_unit": 1.0,
                            "unit": "m",
                            "unit_cost": 1070.46,
                            "commercial_discount_pct": 0.02,
                            "includes_tax_pct": 0.14,
                            "tax_recoverable": True,
                            "losses_pct": [0.04],
                            "loss_mode": "compounding",
                        }
                    ],
                }
            ],
        }
        res_cab = analyze_cost_graph(cable, include_sensitivity=False)
        cab = res_cab["stages"][0]["components"][0]
        expected_uc = float(Decimal("1070.46") * Decimal("0.98") / Decimal("1.14"))
        self.assertAlmostEqual(cab["unit_cost_native"], expected_uc, places=6)
        self.assertEqual(cab["cost_target"], 958.56)

        # 3. 50,000 m3 mega-volume lump-sum amortization precision (2,500,000 / 50,000 = exact 50.00)
        earth = {
            "project": {"item_name": "Rock Excavation", "item_unit": "m3", "analysis_quantity": 50000, "target_currency": "SAR"},
            "stages": [
                {
                    "id": "s1",
                    "name": "Fleet Mobilization",
                    "actor": "Heavy Plant Fleet",
                    "components": [
                        {
                            "id": "mob",
                            "name": "Low-Bed Fleet Setup",
                            "cost_basis": "lump_sum_amortized",
                            "quantity_per_unit": 1,
                            "unit": "lot",
                            "unit_cost": 2500000.0,
                        }
                    ],
                }
            ],
        }
        res_earth = analyze_cost_graph(earth, include_sensitivity=False)
        self.assertEqual(res_earth["stages"][0]["components"][0]["cost_target"], 50.00)

        # 4. Diamond DAG topological permutation invariance across 25 random shuffles
        dag_base = {
            "project": {"item_name": "Diamond DAG", "item_unit": "m2", "analysis_quantity": 700, "target_currency": "EGP"},
            "fx_rates": {"USD": 53.9221, "EUR": 57.65},
            "stages": [
                {
                    "id": "s4_join",
                    "name": "Site Install <8m & >4m",
                    "actor": "Specialist Subcontractor",
                    "depends_on": ["s2_branch_a", "s3_branch_b"],
                    "components": [
                        {"id": "c4", "name": "Crew", "quantity_per_unit": 1.0, "unit_cost": 950.0},
                        {"id": "c4_lump", "name": "Hoist", "cost_basis": "lump_sum_amortized", "quantity_per_unit": 1, "unit_cost": 450000.0},
                    ],
                    "percentage_adders": [{"name": "Access Adder", "pct": 0.04, "basis": "cumulative_cost"}],
                    "margin": {"mode": "margin", "basis": "cumulative_cost", "pct": 0.15},
                    "tax": {"name": "14% VAT", "pct": 0.14, "basis": "cumulative_cost", "recoverable": True},
                },
                {
                    "id": "s3_branch_b",
                    "name": "Glass Branch B",
                    "actor": "Glass Processor",
                    "depends_on": ["s1_root"],
                    "components": [{"id": "c3", "name": "Tempered Panel", "quantity_per_unit": 1.0, "unit_cost": 38.5, "currency": "EUR", "losses_pct": [0.06]}],
                    "margin": {"mode": "markup", "basis": "stage_total", "pct": 0.10},
                },
                {
                    "id": "s2_branch_a",
                    "name": "Metal Branch A",
                    "actor": "Extruder",
                    "depends_on": ["s1_root"],
                    "components": [{"id": "c2", "name": "Extrusion", "quantity_per_unit": 14.5, "unit_cost": 0.65, "currency": "USD"}],
                    "tax": {"name": "2% Non-Rec Stamp", "pct": 0.02, "basis": "stage_total", "recoverable": False},
                },
                {
                    "id": "s1_root",
                    "name": "Primary Metal Root",
                    "actor": "Smelter",
                    "components": [{"id": "c1", "name": "Ingot", "quantity_per_unit": 13.0, "unit_cost": 2.90, "currency": "USD", "losses_pct": [0.07, 0.03]}],
                },
            ],
        }
        ref_res = analyze_cost_graph(dag_base, include_sensitivity=False)
        rng = random.Random(20261222)
        for _ in range(25):
            perm = copy.deepcopy(dag_base)
            rng.shuffle(perm["stages"])
            p_res = analyze_cost_graph(perm, include_sensitivity=False)
            self.assertEqual(
                p_res["summary"]["net_unit_rate_ex_recoverable_tax"],
                ref_res["summary"]["net_unit_rate_ex_recoverable_tax"],
            )

    def test_suite_b_triple_surface_exact_penny_parity_all_graphs(self) -> None:
        """Prove 0.00 penny discrepancy across Python Engine, OOXML (.xlsx), and Node.js V8 (.html) on all shipped examples & 36 multi-market references."""
        self.assertEqual(len(self.example_files), 4)
        self.assertEqual(len(self.reference_files), 36, f"Expected 36 reference graphs in {REFERENCES_DIR}, found {len(self.reference_files)}")
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            for idx, g_path in enumerate(self.all_graphs):
                raw_data = json.loads(g_path.read_text(encoding="utf-8"))
                py_res = analyze_cost_graph(raw_data, include_sensitivity=True)
                py_sum = py_res["summary"]

                xlsx_p = export_to_xlsx(py_res, tmp / f"g_{idx}.xlsx")
                html_p = export_to_html(py_res, tmp / f"g_{idx}.html")

                lo_metrics = _eval_xlsx_via_libreoffice(xlsx_p, tmp / f"lo_{idx}")
                self.assertAlmostEqual(
                    lo_metrics["net_rate"],
                    py_sum["net_unit_rate_ex_recoverable_tax"],
                    places=2,
                    msg=f"XLSX Net Direct Cost mismatch on {g_path.name}",
                )
                self.assertAlmostEqual(lo_metrics["waterfall_total"], py_sum["net_unit_rate_ex_recoverable_tax"], places=2)
                self.assertAlmostEqual(lo_metrics["rec_tax"], py_sum["recoverable_tax_per_unit"], places=2)
                self.assertAlmostEqual(lo_metrics["gross_rate"], py_sum["gross_unit_rate_incl_tax"], places=2)
                self.assertAlmostEqual(lo_metrics["margins"], py_sum["total_actor_margins_per_unit"], places=2)

                py_stage_subs = [s["stage_net_addition"] for s in py_res["stages"]]
                self.assertGreater(len(py_stage_subs), 0)
                self.assertEqual(
                    len(lo_metrics["stage_subtotals"]),
                    len(py_stage_subs),
                    msg=f"XLSX waterfall stage count mismatch on {g_path.name}",
                )
                for s_lo, s_py in zip(lo_metrics["stage_subtotals"], py_stage_subs, strict=True):
                    self.assertAlmostEqual(s_lo, s_py, places=2, msg=f"Stage subtotal drift on {g_path.name}")

                if HAS_NODEJS:
                    js_out = _eval_html_via_nodejs(html_p)
                    js_base = js_out["baseline"]
                    self.assertAlmostEqual(js_base["runningNet"], py_sum["net_unit_rate_ex_recoverable_tax"], places=2)
                    self.assertAlmostEqual(js_base["totalRecTax"], py_sum["recoverable_tax_per_unit"], places=2)
                    self.assertAlmostEqual(js_base["grossRate"], py_sum["gross_unit_rate_incl_tax"], places=2)

                    sorted_first_stage_id = py_res["stages"][0]["id"]
                    mut_py_input = copy.deepcopy(raw_data)
                    for st_in in mut_py_input["stages"]:
                        if st_in["id"] == sorted_first_stage_id and st_in.get("components"):
                            c0 = st_in["components"][0]
                            if "unit_cost" in c0:
                                c0["unit_cost"] = float(c0["unit_cost"]) * 2.0
                            elif "unit_price" in c0:
                                c0["unit_price"] = float(c0["unit_price"]) * 2.0
                            elif isinstance(c0.get("market_quotes"), list) and c0["market_quotes"]:
                                c0["market_quotes"] = [float(q) * 2.0 for q in c0["market_quotes"]]
                            elif isinstance(c0.get("price_range"), dict):
                                c0["price_range"]["low"] = float(c0["price_range"]["low"]) * 2.0
                                c0["price_range"]["high"] = float(c0["price_range"]["high"]) * 2.0
                            break
                    py_mut_res = analyze_cost_graph(mut_py_input, include_sensitivity=False)
                    self.assertAlmostEqual(
                        js_out["afterEdit"]["runningNet"],
                        py_mut_res["summary"]["net_unit_rate_ex_recoverable_tax"],
                        places=2,
                        msg=f"Node.js live-edit recalculation mismatch on {g_path.name}",
                    )

    def test_suite_c_adversarial_security_fuzzing_and_boundaries(self) -> None:
        """40+ adversarial inputs testing NaN/Inf, string-boolean traps, discounts, VAT, cycles, XSS, XML control chars, and Asker margin leaks."""
        valid_min = {
            "project": {
                "item_name": "Valid",
                "asker_role": "Main Contractor",
                "item_unit": "m2",
                "analysis_quantity": 10,
                "target_currency": "EGP",
            },
            "fx_rates": {"EUR": 56.0},
            "stages": [
                {
                    "id": "s1",
                    "name": "S1",
                    "actor": "Supplier",
                    "components": [{"id": "c1", "name": "C1", "quantity_per_unit": 1, "unit_cost": 100, "currency": "EGP"}],
                }
            ],
        }

        def expect_reject(mutator) -> None:
            g = copy.deepcopy(valid_min)
            mutator(g)
            with self.assertRaises(ValidationError):
                analyze_cost_graph(g, include_sensitivity=False)

        for bad in ["NaN", "Infinity", "-Infinity", "nan", "inf", True, False, "abc"]:
            expect_reject(lambda g, b=bad: g["project"].__setitem__("analysis_quantity", b))
            expect_reject(lambda g, b=bad: g["stages"][0]["components"][0].__setitem__("unit_cost", b))
            expect_reject(
                lambda g, b=bad: g["fx_rates"].__setitem__("EUR", b)
                or g["stages"][0]["components"][0].__setitem__("currency", "EUR")
            )

        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("tax_recoverable", "false"))
        expect_reject(lambda g: g["stages"][0].__setitem__("tax", {"pct": 0.14, "recoverable": "false"}))
        expect_reject(
            lambda g: g["project"].__setitem__("allow_asker_margin", "true")
            or g["stages"].append(
                {"id": "s2", "name": "GC OH&P", "actor": "Main Contractor", "components": [], "margin": {"mode": "markup", "pct": 0.10}}
            )
        )
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("commercial_discount_pct", 1.0))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("commercial_discount_pct", -0.05))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("includes_tax_pct", -0.14))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("includes_tax_pct", 2.5))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("conversion_multiplier", 0))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("conversion_multiplier", -1.33))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("category", "magic_bucket"))
        expect_reject(lambda g: g["project"].__setitem__("optional_market_reference_range", {"low": 500, "high": 400}))
        expect_reject(lambda g: g["project"].__setitem__("optional_market_reference_range", {"low": -10, "high": 400}))

        expect_reject(lambda g: g["project"].__setitem__("analysis_quantity", 0))
        expect_reject(lambda g: g["stages"][0]["components"][0].__setitem__("losses_pct", [1.0]))
        expect_reject(lambda g: g["stages"][0].__setitem__("margin", {"mode": "margin", "pct": 1.0}))
        expect_reject(lambda g: g["stages"][0].__setitem__("depends_on", ["s1"]))
        expect_reject(lambda g: g["stages"][0].__setitem__("depends_on", ["ghost_stage"]))
        expect_reject(
            lambda g: g["stages"].append(
                {"id": "s2", "name": "GC OH&P", "actor": "main contractor", "components": [], "margin": {"mode": "markup", "pct": 0.10}}
            )
        )

        hostile = copy.deepcopy(valid_min)
        hostile["project"]["item_name"] = "Spec\x00\x07\x0b\x1f\ufffe\uffff <!--<script> </script><script>globalThis.PWNED=1</script> <20mm"
        hostile["stages"][0]["name"] = "Stage\x0c <img src=x onerror=alert(1)> & 'quote'"
        hostile["stages"][0]["components"][0]["name"] = "Aggregate <20mm & >5mm \u2028\u2029"
        h_res = analyze_cost_graph(hostile, include_sensitivity=False)

        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            xp = export_to_xlsx(h_res, tmp / "hostile.xlsx")
            hp = export_to_html(h_res, tmp / "hostile.html")
            lo_m = _eval_xlsx_via_libreoffice(xp, tmp / "lo_hostile")
            self.assertEqual(lo_m["net_rate"], 100.00)
            if HAS_NODEJS:
                js_h = _eval_html_via_nodejs(hp)
                for rendered in js_h["renderedNames"]:
                    self.assertNotIn("<img", rendered)
                    self.assertNotIn("<20mm", rendered)


if __name__ == "__main__":
    unittest.main(verbosity=2)
