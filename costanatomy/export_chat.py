"""Clean Markdown report formatter for Chat-Only output mode.

Reads strictly from deterministic engine.py output — zero LLM arithmetic.
Reports Direct Cost to Asker (includes all upstream actor margins, strictly excludes Asker's own OH&P),
plus AACE RP 110R-20 market triangulation, practitioner diagnostics, and provenance ledger when present.
"""

from __future__ import annotations

import re
from typing import Any


_WHITESPACE_LINES_RE = re.compile(r"[\r\n\t]+")


def _esc_md_text(value: Any) -> str:
    """Escape raw HTML angle brackets, inline backticks, and line breaks for Markdown prose."""
    if value is None:
        return ""
    txt = _WHITESPACE_LINES_RE.sub(" ", str(value))
    return txt.replace("<", "&lt;").replace(">", "&gt;").replace("`", "\\`")


def _esc_md_cell(value: Any) -> str:
    """Escape pipe delimiters, newlines, backticks, and HTML tags inside GFM Markdown table cells."""
    if value is None:
        return ""
    txt = _WHITESPACE_LINES_RE.sub(" ", str(value))
    txt = txt.replace("\\", "\\\\").replace("|", "\\|")
    return txt.replace("<", "&lt;").replace(">", "&gt;").replace("`", "\\`")


def _esc_code_span(value: Any) -> str:
    """Sanitize text placed inside single-backtick Markdown inline code spans."""
    if value is None:
        return ""
    txt = _WHITESPACE_LINES_RE.sub(" ", str(value))
    return txt.replace("`", "'")


def render_chat_markdown(result: dict[str, Any]) -> str:
    proj = result["project"]
    summ = result["summary"]
    cur_raw = proj["target_currency"]
    unit_raw = proj["item_unit"]
    asker_raw = proj.get("asker_role") or "Main Contractor"

    cur = _esc_md_text(cur_raw)
    unit = _esc_md_text(unit_raw)
    asker = _esc_md_text(asker_raw)
    cur_cell = _esc_md_cell(cur_raw)
    unit_cell = _esc_md_cell(unit_raw)

    lines: list[str] = []
    lines.append(f"# CostAnatomy — {_esc_md_text(proj['item_name'])}")
    lines.append(
        f"**Asker Role:** {asker} (Excl. Asker OH&P) | **Location:** {_esc_md_text(proj.get('location') or 'N/A')} | "
        f"**Unit:** 1 {unit} (Amortization Qty: {proj['analysis_quantity']:,.2f} {unit}) | "
        f"**Depth:** `{_esc_code_span(proj.get('depth_level', ''))}` | **Date:** {_esc_md_text(proj.get('analysis_date') or 'N/A')}"
    )
    if proj.get("specification_summary"):
        lines.append(f"**Spec:** {_esc_md_text(proj['specification_summary'])}")
    lines.append("")

    lines.append("## Executive Direct Cost Summary (Ready for BOQ)")
    lines.append(
        f"- **Direct Cost to {asker} (Excl. Asker OH&P & Recoverable Tax):** "
        f"**{summ['net_unit_rate_ex_recoverable_tax']:,.2f} {cur}/{unit}**"
    )
    lines.append(
        f"- **Upstream Actor Margins Embedded in Direct Cost:** {summ['total_actor_margins_per_unit']:,.2f} {cur}/{unit} "
        f"({summ['total_actor_margins_share_pct']:.1f}% of Direct Cost)"
    )
    non_rec_total = summ["non_recoverable_tax_per_unit"] + summ.get("embedded_non_recoverable_input_tax_per_unit", 0.0)
    if non_rec_total > 0:
        lines.append(
            f"- **Non-Recoverable / Non-Creditable Tax Embedded in Direct Cost:** {non_rec_total:,.2f} {cur}/{unit}"
        )
    rec_tax_disp = summ["recoverable_tax_per_unit"] or summ.get("embedded_recoverable_input_tax_per_unit", 0.0)
    if rec_tax_disp > 0:
        lines.append(
            f"- **Recoverable Tax Footnote (VAT — Excl. from Direct Cost):** {rec_tax_disp:,.2f} {cur}/{unit} "
            f"(Cash Outlay Incl. VAT: {summ['gross_unit_rate_incl_tax']:,.2f} {cur}/{unit})"
        )
    lines.append(
        f"- **Estimate Class (AACE 56R-08):** `{_esc_code_span(summ['aace_class'])}` ({_esc_md_text(summ['aace_label'])}) — "
        f"80% Confidence Band: **{summ['confidence_band_low_rate']:,.2f} to {summ['confidence_band_high_rate']:,.2f} {cur}/{unit}**"
    )
    lines.append("")

    if result.get("market_reconciliation"):
        mr = result["market_reconciliation"]
        lines.append("## Independent Market Reality Triangulation (AACE RP 110R-20)")
        lines.append(
            f"- **Independent Market Envelope:** {mr['market_low']:,.2f} – {mr['market_high']:,.2f} {cur}/{unit} "
            f"| **Status:** `{_esc_code_span(mr['status'])}` (Position: {mr['position_in_envelope_pct']:.1f}%)"
        )
        lines.append("")

    if result.get("quote_check"):
        qc = result["quote_check"]
        lines.append("## Single-Quote Sanity Check (vs. Direct Cost)")
        lines.append(
            f"- **Upstream Quoted Price:** {qc['quoted_unit_price']:,.2f} {cur}/{unit} vs. "
            f"**Direct Cost Benchmark:** {qc['should_cost_net_rate']:,.2f} {cur}/{unit}"
        )
        lines.append(
            f"- **Variance:** {qc['variance_amount']:+,.2f} {cur}/{unit} ({qc['variance_pct']:+.1f}%) — **Status:** `{_esc_code_span(qc['status'])}`"
        )
        lines.append(f"- **Pure Physical Cost Floor (Ex-All-Upstream-Margins):** {qc['direct_cost_floor_ex_margins']:,.2f} {cur}/{unit}")
        lines.append("")

    lines.append("## End-to-End Supply-Chain Waterfall (Upstream to Asker)")
    lines.append(f"| # | Stage | Upstream Actor | Stage Cost ({cur_cell}/{unit_cell}) | Cumulative Cost ({cur_cell}/{unit_cell}) | Share (%) |")
    lines.append("|---:|---|---|---:|---:|---:|")
    for st in result["stages"]:
        lines.append(
            f"| {_esc_md_cell(st['order'])} | {_esc_md_cell(st['name'])} | {_esc_md_cell(st['actor'])} | "
            f"{st['stage_net_addition']:,.2f} | {st['cumulative_net_cost']:,.2f} | {st['share_of_net_rate_pct']:.1f}% |"
        )
    lines.append("")

    if result.get("diagnostics"):
        lines.append("## Cold-Eye Risk & Volatility Diagnostics (AACE RP 31R-03)")
        for diag in result["diagnostics"]:
            lines.append(f"- **`{_esc_code_span(diag['code'])}`:** {_esc_md_text(diag['message'])}")
        lines.append("")

    if result.get("sensitivity"):
        lines.append("## Top Sensitivity Drivers (Impact on Direct Cost)")
        lines.append(f"| Driver | -10% ({cur_cell}) | +10% ({cur_cell}) | +20% ({cur_cell}) |")
        lines.append("|---|---:|---:|---:|")
        for drv in result["sensitivity"]:
            lines.append(
                f"| {_esc_md_cell(drv['driver'])} | {drv['delta_minus_10_pct']:+,.2f} | "
                f"{drv['delta_plus_10_pct']:+,.2f} | {drv['delta_plus_20_pct']:+,.2f} |"
            )
        lines.append("")

    if result.get("sources_ledger"):
        lines.append("## Sources & Provenance Ledger")
        lines.append("| Stage / Component | Confidence | As Of | Source / Reference |")
        lines.append("|---|---|---|---|")
        for src in result["sources_ledger"]:
            lines.append(
                f"| {_esc_md_cell(src.get('item', ''))} | {_esc_md_cell(src.get('confidence', ''))} | "
                f"{_esc_md_cell(src.get('as_of') or '-')} | "
                f"{_esc_md_cell(src.get('source_url') or 'Engineering / user input')} |"
            )
        lines.append("")

    return "\n".join(lines)
