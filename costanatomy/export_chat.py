"""Clean Markdown report formatter for Chat-Only output mode.

Reads strictly from deterministic engine.py output — zero LLM arithmetic.
Reports Direct Cost to Asker (includes all upstream actor margins, strictly excludes Asker's own OH&P),
plus AACE RP 110R-20 market triangulation & practitioner diagnostics when present.
"""

from __future__ import annotations

from typing import Any


def render_chat_markdown(result: dict[str, Any]) -> str:
    proj = result["project"]
    summ = result["summary"]
    cur = proj["target_currency"]
    unit = proj["item_unit"]
    asker = proj.get("asker_role") or "Main Contractor"

    lines: list[str] = []
    lines.append(f"# CostAnatomy — {proj['item_name']}")
    lines.append(
        f"**Asker Role:** {asker} (Excl. Asker OH&P) | **Location:** {proj['location'] or 'N/A'} | "
        f"**Unit:** 1 {unit} (Amortization Qty: {proj['analysis_quantity']:,.2f} {unit}) | "
        f"**Depth:** `{proj['depth_level']}` | **Date:** {proj['analysis_date'] or 'N/A'}"
    )
    if proj.get("specification_summary"):
        lines.append(f"**Spec:** {proj['specification_summary']}")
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
    if summ["recoverable_tax_per_unit"] > 0:
        lines.append(
            f"- **Recoverable Tax Footnote (VAT — Excl. from Direct Cost):** {summ['recoverable_tax_per_unit']:,.2f} {cur}/{unit} "
            f"(Cash Outlay Incl. VAT: {summ['gross_unit_rate_incl_tax']:,.2f} {cur}/{unit})"
        )
    lines.append(
        f"- **Estimate Class (AACE 56R-08):** `{summ['aace_class']}` ({summ['aace_label']}) — "
        f"80% Confidence Band: **{summ['confidence_band_low_rate']:,.2f} to {summ['confidence_band_high_rate']:,.2f} {cur}/{unit}**"
    )
    lines.append("")

    if result.get("market_reconciliation"):
        mr = result["market_reconciliation"]
        lines.append("## Independent Market Reality Triangulation (AACE RP 110R-20)")
        lines.append(
            f"- **Independent Market Envelope:** {mr['market_low']:,.2f} – {mr['market_high']:,.2f} {cur}/{unit} "
            f"| **Status:** `{mr['status']}` (Position: {mr['position_in_envelope_pct']:.1f}%)"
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
            f"- **Variance:** {qc['variance_amount']:+,.2f} {cur}/{unit} ({qc['variance_pct']:+.1f}%) — **Status:** `{qc['status']}`"
        )
        lines.append(f"- **Pure Physical Cost Floor (Ex-All-Upstream-Margins):** {qc['direct_cost_floor_ex_margins']:,.2f} {cur}/{unit}")
        lines.append("")

    lines.append("## End-to-End Supply-Chain Waterfall (Upstream to Asker)")
    lines.append(f"| # | Stage | Upstream Actor | Stage Cost ({cur}/{unit}) | Cumulative Cost ({cur}/{unit}) | Share (%) |")
    lines.append("|---:|---|---|---:|---:|---:|")
    for st in result["stages"]:
        lines.append(
            f"| {st['order']} | {st['name']} | {st['actor']} | "
            f"{st['stage_net_addition']:,.2f} | {st['cumulative_net_cost']:,.2f} | {st['share_of_net_rate_pct']:.1f}% |"
        )
    lines.append("")

    if result.get("diagnostics"):
        lines.append("## Cold-Eye Risk & Volatility Diagnostics (AACE RP 31R-03)")
        for diag in result["diagnostics"]:
            lines.append(f"- **`{diag['code']}`:** {diag['message']}")
        lines.append("")

    if result.get("sensitivity"):
        lines.append("## Top Sensitivity Drivers (Impact on Direct Cost)")
        lines.append(f"| Driver | -10% ({cur}) | +10% ({cur}) | +20% ({cur}) |")
        lines.append("|---|---:|---:|---:|")
        for drv in result["sensitivity"][:6]:
            lines.append(
                f"| {drv['driver']} | {drv['delta_minus_10_pct']:+,.2f} | "
                f"{drv['delta_plus_10_pct']:+,.2f} | {drv['delta_plus_20_pct']:+,.2f} |"
            )
        lines.append("")

    return "\n".join(lines)
