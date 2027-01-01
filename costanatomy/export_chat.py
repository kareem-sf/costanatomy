"""Concise, engineer-to-engineer step-by-step rate build-up formatter for Chat output.

Reads strictly from deterministic engine.py output with zero mental arithmetic and zero em-dashes.
Automatically localizes to Arabic (RTL for pure Arabic or Mixed Arabic/English) or English (LTR for pure English).
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Any
from urllib.parse import urlparse

from ._attribution import (
    AUTHOR_NAME,
    AUTHOR_NAME_AR,
    COPYRIGHT_YEAR,
    EDITION_AR,
    EDITION_EN,
    TOOL_LABEL,
    WEBSITE_HOST,
    WEBSITE_URL,
)
from ._buildup import (
    PILLAR_DEFS,
    _q4,
    _q_dec,
    contains_arabic,
    format_currency_label,
    format_rate_unit_label,
    format_unit_label,
    get_currency_decimals,
    sanitize_rtl_text,
    wrap_ltr_math,
    wrap_rtl_math,
)


_WHITESPACE_LINES_RE = re.compile(r"[\r\n\t]+")


def _esc_md_text(value: Any, is_rtl: bool = False) -> str:
    """Escape raw HTML angle brackets, Markdown formatting chars, inline backticks, and line breaks."""
    if value is None:
        return ""
    txt = _WHITESPACE_LINES_RE.sub(" ", str(value)).replace("\u2014", "-")
    if is_rtl:
        txt = sanitize_rtl_text(txt)
    txt = txt.replace("\\", "\\\\")
    txt = txt.replace("<", "&lt;").replace(">", "&gt;")
    for ch in ("`", "*", "_", "[", "]", "|"):
        txt = txt.replace(ch, f"\\{ch}")
    return txt


def _fmt_rate(val: Any, is_currency: bool = True, cur_dec: int = 2, is_fx: bool = False) -> str:
    d = Decimal(str(val))
    if is_fx:
        q = _q4(d)
        txt = f"{float(q):,.4f}"
        if "." in txt:
            whole, frac = txt.split(".", 1)
            frac = frac.rstrip("0")
            if len(frac) < 2:
                frac = frac.ljust(2, "0")
            return f"{whole}.{frac}"
        return txt
    if is_currency:
        md = max(0, min(6, int(cur_dec)))
        if d != 0 and abs(d) < Decimal("1").scaleb(-md):
            q = _q4(d)
            txt = f"{float(q):,.4f}"
            return txt.rstrip("0").rstrip(".") if "." in txt else txt
        qd = _q_dec(d, md)
        return f"{float(qd):,.{md}f}"
    q4 = d.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    txt = f"{float(q4):,.4f}"
    if "." in txt:
        txt = txt.rstrip("0").rstrip(".")
    return txt


def _short_source_domain(url: str) -> str:
    if not url:
        return ""
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        host = ""
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return ""
    safe_url = (
        url.replace(" ", "%20")
        .replace("(", "%28")
        .replace(")", "%29")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )
    if contains_arabic(host):
        lbl = _esc_md_text(host, True)
    else:
        lbl = wrap_ltr_math(_esc_md_text(host, False))
    return f" ([{lbl}]({safe_url}))" if safe_url.startswith("https://") else f" ({lbl})"


def render_chat_markdown(result: dict[str, Any]) -> str:
    proj = result["project"]
    summ = result["summary"]
    is_rtl = bool(proj.get("is_rtl", False))

    raw_cur = str(proj["target_currency"])
    cur_dec = int(proj.get("currency_decimals", get_currency_decimals(raw_cur)))
    raw_unit = str(proj["item_unit"])
    raw_eng_unit = str(proj.get("engineering_unit") or raw_unit)

    def _fmt_money(v: Any) -> str:
        return _fmt_rate(v, is_currency=True, cur_dec=cur_dec)

    cur_lbl = _esc_md_text(format_currency_label(raw_cur, is_rtl), is_rtl)
    unit_lbl = _esc_md_text(format_unit_label(raw_unit, is_rtl), is_rtl)
    eng_unit_lbl = _esc_md_text(format_unit_label(raw_eng_unit, is_rtl), is_rtl)
    boq_rate_lbl = _esc_md_text(format_rate_unit_label(raw_cur, raw_unit, is_rtl), is_rtl)
    eng_rate_lbl = _esc_md_text(format_rate_unit_label(raw_cur, raw_eng_unit, is_rtl), is_rtl)

    eng_factor = float(proj.get("engineering_to_boq_factor", 1.0))
    has_conv = abs(eng_factor - 1.0) > 1e-9
    work_rate_lbl = eng_rate_lbl if has_conv else boq_rate_lbl
    asker = _esc_md_text(proj.get("asker_role") or ("المقاول الرئيسي" if is_rtl else "Main Contractor"), is_rtl)
    qty_raw_fmt = _fmt_rate(proj.get("analysis_quantity_exact", proj["analysis_quantity"]), is_currency=True, cur_dec=2)
    qty_txt = wrap_ltr_math(qty_raw_fmt) if is_rtl else qty_raw_fmt
    loc = _esc_md_text(proj.get("location") or ("غير محدد" if is_rtl else "N/A"), is_rtl)
    raw_dt = _esc_md_text(proj.get("analysis_date") or ("غير محدد" if is_rtl else "N/A"), False)
    dt = wrap_ltr_math(raw_dt) if (is_rtl and not re.search(r"[\u0600-\u06FF]", raw_dt)) else raw_dt

    pillar_summary = result.get("pillar_summary") or []
    has_pillars = len(pillar_summary) > 0

    lines: list[str] = []
    if is_rtl:
        lines.append(f"## بطاقة بناء السعر ({TOOL_LABEL}): {_esc_md_text(proj['item_name'], True)}")
        meta_parts = [
            f"**الجهة الطالبة:** {asker}",
            f"**الموقع:** {loc}",
            f"**الكمية:** {qty_txt} {unit_lbl}",
            f"**التاريخ:** {dt}",
        ]
        lines.append(" | ".join(meta_parts))
        if proj.get("specification_summary"):
            lines.append(f"**التوصيف الفني:** {_esc_md_text(proj['specification_summary'], True)}")
    else:
        lines.append(f"## {TOOL_LABEL} - Rate Build-Up: {_esc_md_text(proj['item_name'], False)}")
        meta_parts = [
            f"**Role:** {asker}",
            f"**Location:** {loc}",
            f"**Quantity:** {qty_txt} {unit_lbl}",
            f"**Date:** {dt}",
        ]
        lines.append(" | ".join(meta_parts))
        if proj.get("specification_summary"):
            lines.append(f"**Specification:** {_esc_md_text(proj['specification_summary'], False)}")
    lines.append("")

    # Part 1: Approved Primary Inputs (Ex-VAT)
    primary_inputs = result.get("primary_inputs") or []
    if is_rtl:
        lines.append("### 1. المدخلات الأولية المعتمدة (صافية بدون ضريبة القيمة المضافة)")
    else:
        lines.append("### 1. Approved Primary Inputs (Net Ex-VAT)")

    def _append_primary_input_line(inp: dict[str, Any]) -> None:
        raw_nm = (inp.get("name_ar") or inp.get("name")) if is_rtl else (inp.get("name_en") or inp.get("name"))
        nm = _esc_md_text(raw_nm, is_rtl)
        iu_raw = inp.get("unit_ar") if is_rtl else (inp.get("unit_en") or inp.get("unit") or "")
        iu = _esc_md_text(iu_raw or format_unit_label(str(inp.get("unit") or ""), is_rtl), is_rtl)
        icur_code = str(inp.get("currency") or "")
        is_money = icur_code not in ("", "-")
        is_fx = inp.get("resource_group") == "fx"
        inp_cur_dec = get_currency_decimals(icur_code) if is_money else cur_dec
        icur_disp = _esc_md_text(
            (inp.get("currency_ar") if is_rtl else inp.get("currency_en"))
            or format_currency_label(icur_code, is_rtl),
            is_rtl,
        )
        icur_suffix = f" {icur_disp}" if is_money else ""
        lo_raw = _fmt_rate(inp["low"], is_currency=is_money, cur_dec=inp_cur_dec, is_fx=is_fx)
        hi_raw = _fmt_rate(inp["high"], is_currency=is_money, cur_dec=inp_cur_dec, is_fx=is_fx)
        mn_raw = _fmt_rate(inp["mean"], is_currency=is_money, cur_dec=inp_cur_dec, is_fx=is_fx)
        lo_txt = wrap_ltr_math(lo_raw) if is_rtl else lo_raw
        hi_txt = wrap_ltr_math(hi_raw) if is_rtl else hi_raw
        mn_txt = wrap_ltr_math(mn_raw) if is_rtl else mn_raw
        src_link = _short_source_domain(str(inp.get("source_url") or ""))
        is_fixed = bool(inp.get("is_regulated_fixed")) or abs(float(inp["high"]) - float(inp["low"])) < 1e-9

        if is_rtl:
            if is_fixed:
                lines.append(f"- **{nm}** ({iu}): **{mn_txt}{icur_suffix}**{src_link}")
            else:
                lines.append(
                    f"- **{nm}** ({iu}): النطاق من {lo_txt} إلى {hi_txt}{icur_suffix} | "
                    f"**المتوسط المعتمد: {mn_txt}{icur_suffix}**{src_link}"
                )
        else:
            if is_fixed:
                lines.append(f"- **{nm}** ({iu}): **{mn_txt}{icur_suffix}**{src_link}")
            else:
                lines.append(
                    f"- **{nm}** ({iu}): Range {lo_txt} to {hi_txt}{icur_suffix} | "
                    f"**Approved Mean: {mn_txt}{icur_suffix}**{src_link}"
                )

    if has_pillars:
        for p_idx in sorted(PILLAR_DEFS.keys()):
            p_inps = [inp for inp in primary_inputs if int(inp.get("pillar") or 0) == p_idx]
            if not p_inps:
                continue
            p_hdr = PILLAR_DEFS[p_idx]["title_ar" if is_rtl else "title_en"]
            lines.append(f"#### {_esc_md_text(p_hdr, is_rtl)}")
            for inp in p_inps:
                _append_primary_input_line(inp)
        other_inps = [inp for inp in primary_inputs if int(inp.get("pillar") or 0) not in PILLAR_DEFS]
        for inp in other_inps:
            _append_primary_input_line(inp)
    else:
        for inp in primary_inputs:
            _append_primary_input_line(inp)
    lines.append("")

    # Part 2: Step-by-Step Rate Build-Up Equations (100% Bidi-isolated pure numeric formulas)
    calc_steps = result.get("calculation_steps") or []
    if is_rtl:
        unit_note = f" (الحساب على أساس 1 {eng_unit_lbl} ثم التحويل إلى {unit_lbl})" if has_conv else f" (لكل 1 {unit_lbl})"
        lines.append(f"### 2. خطوات بناء السعر بالمعادلات{unit_note}")
    else:
        unit_note = f" (Built per 1 {eng_unit_lbl}, then converted to {unit_lbl})" if has_conv else f" (Per 1 {unit_lbl})"
        lines.append(f"### 2. Step-by-Step Calculation Equations{unit_note}")

    cur_step_pillar = -1
    emitted_final_conv_hdr = False
    for stp in calc_steps:
        if has_pillars:
            sp = int(stp.get("pillar") or 0)
            if sp in PILLAR_DEFS and sp != cur_step_pillar:
                cur_step_pillar = sp
                p_hdr = PILLAR_DEFS[sp]["title_ar" if is_rtl else "title_en"]
                lines.append(f"#### {_esc_md_text(p_hdr, is_rtl)}")
            elif sp == 0 and stp.get("kind") in ("unit_conversion", "project_total") and not emitted_final_conv_hdr:
                emitted_final_conv_hdr = True
                f_hdr = "التحويل لوحدة المقايسة وإجمالي الكمية" if is_rtl else "BOQ Unit Conversion & Full Quantity Total"
                lines.append(f"#### {f_hdr}")

        step_idx = int(stp["step"])
        t_txt = _esc_md_text(stp["title_ar"] if is_rtl else stp["title_en"], is_rtl)
        formula_raw = str(stp.get("formula") or "").strip()
        if formula_raw:
            basis_txt = _esc_md_text((stp.get("basis_ar") if is_rtl else stp.get("basis_en")) or "", is_rtl)
            u_txt = _esc_md_text((stp.get("unit_ar") if is_rtl else stp.get("unit_en")) or "", is_rtl)
            code_pill = f"`{wrap_rtl_math(formula_raw)}`" if is_rtl else f"`{formula_raw}`"
            basis_part = f" ({basis_txt})" if basis_txt else ""
            unit_part = f" **{u_txt}**" if u_txt else ""
            if is_rtl:
                lines.append(f"- **الخطوة {step_idx} - {t_txt}**{basis_part}:  \n  {code_pill}{unit_part}")
            else:
                lines.append(f"- **Step {step_idx} - {t_txt}**{basis_part}:  \n  {code_pill}{unit_part}")
        else:
            eq_fallback = _esc_md_text(stp["equation_ar"] if is_rtl else stp["equation_en"], is_rtl)
            if is_rtl:
                lines.append(f"- **الخطوة {step_idx} - {t_txt}:**  \n  {eq_fallback}")
            else:
                lines.append(f"- **Step {step_idx} - {t_txt}:**  \n  {eq_fallback}")
    lines.append("")

    # Part 3: Final Direct Cost Summary
    net_boq = float(summ["net_unit_rate_ex_recoverable_tax"])
    net_eng = float(summ.get("net_engineering_unit_rate", net_boq))
    tot_net = float(summ["total_project_net_cost"])
    rec_tax = float(summ["recoverable_tax_per_unit"])
    non_rec = float(summ["non_recoverable_tax_per_unit"] + summ.get("embedded_non_recoverable_input_tax_per_unit", 0.0))
    gross_boq = float(summ["gross_unit_rate_incl_tax"])

    if is_rtl:
        lines.append("### 3. الخلاصة النهائية للتكلفة المباشرة")
        for ps_row in pillar_summary:
            p_lbl = _esc_md_text(ps_row["title_ar"], True)
            p_w = wrap_ltr_math(_fmt_money(ps_row["amount_work"]))
            p_b = wrap_ltr_math(_fmt_money(ps_row["amount_boq"]))
            if has_conv:
                lines.append(f"- **{p_lbl}:** {p_w} {work_rate_lbl} ({p_b} {boq_rate_lbl})")
            else:
                lines.append(f"- **{p_lbl}:** {p_w} {work_rate_lbl}")
        if has_conv:
            lines.append(f"- **التكلفة المباشرة الصافية لكل 1 {eng_unit_lbl}:** **{wrap_ltr_math(_fmt_money(net_eng))} {eng_rate_lbl}**")
        lines.append(
            f"- **التكلفة المباشرة الصافية لوحدة المقايسة (1 {unit_lbl}):** **{wrap_ltr_math(_fmt_money(net_boq))} {boq_rate_lbl}** "
            f"(بدون المصاريف الإدارية والأرباح الخاصة بـ {asker} وبدون ضريبة القيمة المضافة المستردة)"
        )
        lines.append(f"- **إجمالي التكلفة المباشرة لكامل الكمية ({qty_txt} {unit_lbl}):** **{wrap_ltr_math(_fmt_money(tot_net))} {cur_lbl}**")
        if non_rec > 0:
            lines.append(f"- **ضرائب غير مستردة محملة ضمن التكلفة المباشرة:** {wrap_ltr_math(_fmt_money(non_rec))} {boq_rate_lbl}")
        if rec_tax > 0:
            lines.append(
                f"- **ضريبة القيمة المضافة المستردة (معزولة خارج التكلفة):** {wrap_ltr_math(_fmt_money(rec_tax))} {boq_rate_lbl} "
                f"(إجمالي التدفق النقدي شامل الضريبة: {wrap_ltr_math(_fmt_money(gross_boq))} {boq_rate_lbl})"
            )
    else:
        lines.append("### 3. Final Direct Cost Summary")
        for ps_row in pillar_summary:
            p_lbl = _esc_md_text(ps_row["title_en"], False)
            p_w = _fmt_money(ps_row["amount_work"])
            p_b = _fmt_money(ps_row["amount_boq"])
            if has_conv:
                lines.append(f"- **{p_lbl}:** {p_w} {work_rate_lbl} ({p_b} {boq_rate_lbl})")
            else:
                lines.append(f"- **{p_lbl}:** {p_w} {work_rate_lbl}")
        if has_conv:
            lines.append(f"- **Net Direct Cost per 1 {eng_unit_lbl}:** **{_fmt_money(net_eng)} {eng_rate_lbl}**")
        lines.append(
            f"- **Net Direct Cost per BOQ Unit (1 {unit_lbl}):** **{_fmt_money(net_boq)} {boq_rate_lbl}** "
            f"(excludes {asker} OH&P and recoverable VAT)"
        )
        lines.append(f"- **Total Direct Cost for Full Quantity ({qty_txt} {unit_lbl}):** **{_fmt_money(tot_net)} {cur_lbl}**")
        if non_rec > 0:
            lines.append(f"- **Non-Recoverable Tax Included in Direct Cost:** {_fmt_money(non_rec)} {boq_rate_lbl}")
        if rec_tax > 0:
            lines.append(
                f"- **Recoverable VAT (Isolated Outside Direct Cost):** {_fmt_money(rec_tax)} {boq_rate_lbl} "
                f"(Cash Outlay Incl. VAT: {_fmt_money(gross_boq)} {boq_rate_lbl})"
            )

    exec_cmp = result.get("execution_comparison")
    if isinstance(exec_cmp, dict):
        ins_pct_val = float(exec_cmp.get("direct_labor_social_insurance_pct", 0.0)) * 100.0
        sub_boq = float(exec_cmp.get("subcontractor_net_boq", net_boq))
        sub_work = float(exec_cmp.get("subcontractor_net_work", net_eng))
        sub_tot = float(exec_cmp.get("subcontractor_total_project", tot_net))
        inh_boq = float(exec_cmp.get("in_house_net_boq", net_boq))
        inh_work = float(exec_cmp.get("in_house_net_work", net_eng))
        inh_tot = float(exec_cmp.get("in_house_total_project", tot_net))
        sav_boq = float(exec_cmp.get("savings_boq", 0.0))
        sav_work = float(exec_cmp.get("savings_work", 0.0))
        sav_tot = float(exec_cmp.get("savings_total_project", 0.0))
        sav_pct = float(exec_cmp.get("savings_pct", 0.0))
        ins_boq = float(exec_cmp.get("in_house_social_insurance_boq", 0.0))
        ins_work = float(exec_cmp.get("in_house_social_insurance_work", 0.0))
        lines.append("")
        if is_rtl:
            lines.append("### 4. مقارنة أسلوب التنفيذ (مقاول باطن مصنعيات مقابل عمالة الشركة الذاتية)")
            if has_conv:
                lines.append(
                    f"- **التنفيذ بمقاول باطن مصنعيات:** **{wrap_ltr_math(_fmt_money(sub_work))} {eng_rate_lbl}** "
                    f"(**{wrap_ltr_math(_fmt_money(sub_boq))} {boq_rate_lbl}** | إجمالي الكمية: {wrap_ltr_math(_fmt_money(sub_tot))} {cur_lbl})"
                )
                lines.append(
                    f"- **التنفيذ بعمالة الشركة الذاتية** (بحذف هامش مقاول الباطن وتمويل مستخلصاته وتأمينات المقاولات، "
                    f"وإضافة تأمينات العمالة الدائمة على الأجور الأساسية {wrap_ltr_math(f'{ins_pct_val:.2f}%')} بقيمة {wrap_ltr_math(_fmt_money(ins_work))} {eng_rate_lbl}): "
                    f"**{wrap_ltr_math(_fmt_money(inh_work))} {eng_rate_lbl}** "
                    f"(**{wrap_ltr_math(_fmt_money(inh_boq))} {boq_rate_lbl}** | إجمالي الكمية: {wrap_ltr_math(_fmt_money(inh_tot))} {cur_lbl})"
                )
                sav_dir = "وفر متوقع بالتنفيذ الذاتي" if sav_boq >= 0 else "زيادة تكلفة بالتنفيذ الذاتي"
                lines.append(
                    f"- **صافي الفارق ({sav_dir}):** **{wrap_ltr_math(_fmt_money(abs(sav_work)))} {eng_rate_lbl}** "
                    f"({wrap_ltr_math(_fmt_money(abs(sav_boq)))} {boq_rate_lbl} | {wrap_ltr_math(f'{abs(sav_pct):.2f}%')} | "
                    f"إجمالي المشروع: **{wrap_ltr_math(_fmt_money(abs(sav_tot)))} {cur_lbl}**)"
                )
            else:
                lines.append(
                    f"- **التنفيذ بمقاول باطن مصنعيات:** **{wrap_ltr_math(_fmt_money(sub_boq))} {boq_rate_lbl}** "
                    f"(إجمالي الكمية: {wrap_ltr_math(_fmt_money(sub_tot))} {cur_lbl})"
                )
                lines.append(
                    f"- **التنفيذ بعمالة الشركة الذاتية** (تأمينات العمالة الدائمة على الأجور الأساسية {wrap_ltr_math(f'{ins_pct_val:.2f}%')} = "
                    f"{wrap_ltr_math(_fmt_money(ins_boq))} {boq_rate_lbl}): **{wrap_ltr_math(_fmt_money(inh_boq))} {boq_rate_lbl}** "
                    f"(إجمالي الكمية: {wrap_ltr_math(_fmt_money(inh_tot))} {cur_lbl})"
                )
                sav_dir = "وفر متوقع بالتنفيذ الذاتي" if sav_boq >= 0 else "زيادة تكلفة بالتنفيذ الذاتي"
                lines.append(
                    f"- **صافي الفارق ({sav_dir}):** **{wrap_ltr_math(_fmt_money(abs(sav_boq)))} {boq_rate_lbl}** "
                    f"({wrap_ltr_math(f'{abs(sav_pct):.2f}%')} | إجمالي المشروع: **{wrap_ltr_math(_fmt_money(abs(sav_tot)))} {cur_lbl}**)"
                )
        else:
            lines.append("### 4. Execution Method Comparison (Subcontractor vs. In-House Direct Labor)")
            if has_conv:
                lines.append(
                    f"- **Labor-Only Subcontractor:** **{_fmt_money(sub_work)} {eng_rate_lbl}** "
                    f"(**{_fmt_money(sub_boq)} {boq_rate_lbl}** | Full Qty: {_fmt_money(sub_tot)} {cur_lbl})"
                )
                lines.append(
                    f"- **In-House Direct Labor** (removes subcontractor margin, financing & contracting insurance; "
                    f"applies permanent-payroll insurance on base wages {ins_pct_val:.2f}% = {_fmt_money(ins_work)} {eng_rate_lbl}): "
                    f"**{_fmt_money(inh_work)} {eng_rate_lbl}** (**{_fmt_money(inh_boq)} {boq_rate_lbl}** | Full Qty: {_fmt_money(inh_tot)} {cur_lbl})"
                )
                sav_dir = "In-House Saving" if sav_boq >= 0 else "In-House Premium"
                lines.append(
                    f"- **Net Difference ({sav_dir}):** **{_fmt_money(abs(sav_work))} {eng_rate_lbl}** "
                    f"({_fmt_money(abs(sav_boq))} {boq_rate_lbl} | {abs(sav_pct):.2f}% | Project Total: **{_fmt_money(abs(sav_tot))} {cur_lbl}**)"
                )
            else:
                lines.append(
                    f"- **Labor-Only Subcontractor:** **{_fmt_money(sub_boq)} {boq_rate_lbl}** (Full Qty: {_fmt_money(sub_tot)} {cur_lbl})"
                )
                lines.append(
                    f"- **In-House Direct Labor** (permanent-payroll insurance on base wages {ins_pct_val:.2f}% = {_fmt_money(ins_boq)} {boq_rate_lbl}): "
                    f"**{_fmt_money(inh_boq)} {boq_rate_lbl}** (Full Qty: {_fmt_money(inh_tot)} {cur_lbl})"
                )
                sav_dir = "In-House Saving" if sav_boq >= 0 else "In-House Premium"
                lines.append(
                    f"- **Net Difference ({sav_dir}):** **{_fmt_money(abs(sav_boq))} {boq_rate_lbl}** "
                    f"({abs(sav_pct):.2f}% | Project Total: **{_fmt_money(abs(sav_tot))} {cur_lbl}**)"
                )

    lines.append("")
    lines.append("---")
    if is_rtl:
        host_lbl = wrap_ltr_math(WEBSITE_HOST)
        lines.append(
            f"*تم الإنشاء بواسطة {TOOL_LABEL} · جميع الحقوق محفوظة © {COPYRIGHT_YEAR} {AUTHOR_NAME_AR} "
            f"([{host_lbl}]({WEBSITE_URL})) · {EDITION_AR}*"
        )
    else:
        lines.append(
            f"*Generated by {TOOL_LABEL} · © {COPYRIGHT_YEAR} {AUTHOR_NAME} "
            f"([{WEBSITE_HOST}]({WEBSITE_URL})) · {EDITION_EN}*"
        )

    return "\n".join(lines)

