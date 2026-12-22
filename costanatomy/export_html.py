"""Single-file offline Basic Black & White interactive HTML exporter for CostAnatomy.

Zero external dependencies (100% Python 3 Standard Library).
Features:
  - Minimalist monochrome B&W aesthetic (#FAFAFA ground, #171717 ink, hairline borders)
  - Full client-side HTML escaping (`escHtml`) preventing XSS and `<20mm` BOQ tag breakage
  - Exact ROUND_HALF_UP per-line 2-decimal math matching Python engine & Excel OOXML to 0.00
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


LOGO_SVG_INLINE = (
    '<svg width="28" height="28" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
    '<rect x="6" y="6" width="36" height="36" stroke="#171717" stroke-width="2.5"/>'
    '<line x1="6" y1="34" x2="34" y2="6" stroke="#171717" stroke-width="2.5"/>'
    '<line x1="16" y1="42" x2="42" y2="16" stroke="#171717" stroke-width="1.4" stroke-dasharray="3 3"/>'
    '<line x1="6" y1="20" x2="20" y2="20" stroke="#171717" stroke-width="1.4"/>'
    '<line x1="28" y1="28" x2="42" y2="28" stroke="#171717" stroke-width="1.4"/>'
    '<circle cx="24" cy="24" r="3" fill="#171717"/>'
    "</svg>"
)


def export_to_html(result: dict[str, Any], output_path: str | Path) -> Path:
    proj = result["project"]
    summ = result["summary"]
    cur = proj["target_currency"]
    unit = proj["item_unit"]

    safe_json = (
        json.dumps(result, ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )

    quote_card_html = ""
    if result.get("quote_check"):
        qc = result["quote_check"]
        quote_card_html = f"""
        <div class="kpi">
          <div class="kpi-label">Quoted Price Variance</div>
          <div class="kpi-val" id="kpi-variance">{qc['variance_pct']:+.1f}%</div>
          <div class="kpi-sub" id="kpi-variance-sub">Quote {qc['quoted_unit_price']:,.2f} vs Direct Cost {qc['should_cost_net_rate']:,.2f} ({html.escape(qc['status'])})</div>
        </div>
        """

    sensitivity_rows = "".join(
        f"<tr>"
        f"<td>{html.escape(d['driver'])}</td>"
        f"<td class='mono'>{html.escape(d['driver_type'])}</td>"
        f"<td class='num'>{d['delta_minus_10_pct']:+,.2f}</td>"
        f"<td class='num'>{d['delta_plus_10_pct']:+,.2f}</td>"
        f"<td class='num'>{d['delta_plus_20_pct']:+,.2f}</td>"
        f"</tr>"
        for d in (result.get("sensitivity") or [])
    )

    sources_rows = "".join(
        f"<tr>"
        f"<td>{html.escape(s['item'])}</td>"
        f"<td class='mono'>{html.escape(s['confidence'])}</td>"
        f"<td class='mono'>{html.escape(s['as_of'] or '-')}</td>"
        f"<td class='url'>{html.escape(s['source_url'] or 'Engineering / user input')}</td>"
        f"</tr>"
        for s in (result.get("sources_ledger") or [])
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>CostAnatomy — {html.escape(proj['item_name'])}</title>
<style>
  :root {{
    --bg: #FAFAFA;
    --surface: #FFFFFF;
    --ink: #171717;
    --muted: #525252;
    --border: rgba(0, 0, 0, 0.12);
    --header-bg: #EDEDED;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 28px 20px 60px;
    background: var(--bg);
    color: var(--ink);
    font-family: "IBM Plex Sans", "IBM Plex Sans Arabic", -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
    font-size: 14px;
    line-height: 1.55;
    font-variant-numeric: tabular-nums;
  }}
  .wrap {{ max-width: 1080px; margin: 0 auto; }}
  header {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    border-bottom: 2px solid var(--ink);
    padding-bottom: 14px;
    margin-bottom: 20px;
  }}
  .brand {{ display: flex; align-items: center; gap: 10px; }}
  .brand-name {{ font-size: 18px; font-weight: 700; letter-spacing: -0.02em; }}
  .brand-sub {{ font-size: 12px; color: var(--muted); }}
  h1 {{ margin: 6px 0 4px; font-size: 22px; font-weight: 700; letter-spacing: -0.02em; }}
  .meta {{ font-size: 12px; color: var(--muted); }}
  .badge {{
    display: inline-block;
    border: 1px solid var(--ink);
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.03em;
  }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 12px;
    margin-bottom: 24px;
  }}
  .kpi {{
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 14px 16px;
  }}
  .kpi-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
  .kpi-val {{ font-size: 22px; font-weight: 700; margin: 4px 0; }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); }}
  h2 {{
    font-size: 15px;
    font-weight: 700;
    margin: 26px 0 10px;
    padding-bottom: 6px;
    border-bottom: 1px solid var(--ink);
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .flow {{
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-bottom: 18px;
  }}
  .flow-row {{
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 10px 14px;
    display: grid;
    grid-template-columns: 34px 1.6fr 1.1fr 1.6fr 120px 70px;
    gap: 10px;
    align-items: center;
  }}
  .step-num {{ font-weight: 700; font-size: 12px; color: var(--muted); }}
  .bar-track {{ width: 100%; height: 10px; background: #EFEFEF; border: 1px solid rgba(0,0,0,0.08); }}
  .bar-fill {{ height: 100%; background: #171717; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    background: var(--surface);
    border: 1px solid var(--border);
    margin-bottom: 18px;
  }}
  th, td {{
    border: 1px solid var(--border);
    padding: 7px 10px;
    text-align: left;
    vertical-align: top;
  }}
  th {{ background: var(--header-bg); font-weight: 700; font-size: 12px; }}
  td.num, th.num {{ text-align: right; white-space: nowrap; }}
  .mono {{ font-family: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }}
  .url {{ word-break: break-all; font-size: 12px; color: var(--muted); }}
  .stage-hdr td {{ background: #F4F4F4; font-weight: 700; }}
  .stage-sub td {{ font-weight: 700; background: #FAFAFA; }}
  input.edit-num {{
    width: 96px;
    padding: 3px 6px;
    border: 1px solid #999;
    background: #FFF;
    color: #171717;
    text-align: right;
    font: inherit;
  }}
  button.reset-btn {{
    background: #FFF;
    color: #171717;
    border: 1px solid #171717;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }}
  button.reset-btn:hover {{ background: #171717; color: #FFF; }}
  footer {{
    margin-top: 32px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
    font-size: 12px;
    color: var(--muted);
    display: flex;
    justify-content: space-between;
  }}
  @media (max-width: 760px) {{
    .flow-row {{ grid-template-columns: 28px 1fr; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <div class="brand">
        {LOGO_SVG_INLINE}
        <div>
          <div class="brand-name">CostAnatomy</div>
          <div class="brand-sub">Dissect every rate down to its raw origin.</div>
        </div>
      </div>
      <h1>{html.escape(proj['item_name'])}</h1>
      <div class="meta">
        Asker Role: {html.escape(proj.get('asker_role') or 'Main Contractor')} (Excl. Asker OH&amp;P) &middot;
        Location: {html.escape(proj['location'] or 'N/A')} &middot;
        Unit: 1 {html.escape(unit)} (Amortization Qty: {proj['analysis_quantity']:,.2f} {html.escape(unit)}) &middot;
        Depth: <span class="mono">{html.escape(proj['depth_level'])}</span> &middot;
        Date: {html.escape(proj['analysis_date'] or 'N/A')}
      </div>
      {f"<div class='meta'>Spec: {html.escape(proj['specification_summary'])}</div>" if proj.get('specification_summary') else ""}
    </div>
    <div>
      <span class="badge">{html.escape(summ['aace_class'])}</span>
    </div>
  </header>

  <section class="kpis">
    <div class="kpi">
      <div class="kpi-label">Direct Cost to Asker (Excl. Asker OH&amp;P)</div>
      <div class="kpi-val" id="kpi-net">{summ['net_unit_rate_ex_recoverable_tax']:,.2f} {html.escape(cur)}</div>
      <div class="kpi-sub">per 1 {html.escape(unit)} (Ready for BOQ)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Cash Outlay Incl. Recoverable Tax</div>
      <div class="kpi-val" id="kpi-gross">{summ['gross_unit_rate_incl_tax']:,.2f} {html.escape(cur)}</div>
      <div class="kpi-sub" id="kpi-tax">Recoverable Tax: {summ['recoverable_tax_per_unit']:,.2f} {html.escape(cur)}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Upstream Actor Margins</div>
      <div class="kpi-val" id="kpi-margins">{summ['total_actor_margins_share_pct']:.1f}%</div>
      <div class="kpi-sub" id="kpi-margins-amt">{summ['total_actor_margins_per_unit']:,.2f} {html.escape(cur)}/{html.escape(unit)}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">AACE 80% Confidence Band</div>
      <div class="kpi-val" id="kpi-band">{summ['confidence_band_low_rate']:,.0f} – {summ['confidence_band_high_rate']:,.0f}</div>
      <div class="kpi-sub">{html.escape(summ['aace_label'])}</div>
    </div>
    {quote_card_html}
  </section>

  <h2><span>1. End-to-End Supply-Chain Flow</span><span class="meta">Raw Origin &rarr; Direct Cost to Asker</span></h2>
  <div class="flow" id="flow-container"></div>

  <h2>
    <span>2. Interactive Cost Dissection (Edit Any Unit Cost Live)</span>
    <button class="reset-btn" id="btn-reset" type="button">Reset Baseline</button>
  </h2>
  <table>
    <thead>
      <tr>
        <th>Stage / Item</th>
        <th>Actor</th>
        <th class="num">Net Qty</th>
        <th class="num">Loss Mult</th>
        <th class="num">Unit Cost (Editable)</th>
        <th>Curr.</th>
        <th class="num">FX</th>
        <th class="num">Cost ({html.escape(cur)}/{html.escape(unit)})</th>
        <th>Confidence</th>
      </tr>
    </thead>
    <tbody id="dissection-body"></tbody>
  </table>

  <h2><span>3. Top Sensitivity Drivers (Engine Baseline)</span></h2>
  <table>
    <thead>
      <tr>
        <th>Driver</th>
        <th>Type</th>
        <th class="num">-10% ({html.escape(cur)})</th>
        <th class="num">+10% ({html.escape(cur)})</th>
        <th class="num">+20% ({html.escape(cur)})</th>
      </tr>
    </thead>
    <tbody>
      {sensitivity_rows or '<tr><td colspan="5">No sensitivity drivers computed.</td></tr>'}
    </tbody>
  </table>

  <h2><span>4. Sources &amp; Provenance Ledger</span></h2>
  <table>
    <thead>
      <tr>
        <th>Stage / Component</th>
        <th>Confidence</th>
        <th>As Of</th>
        <th>Source URL / Reference</th>
      </tr>
    </thead>
    <tbody>
      {sources_rows}
    </tbody>
  </table>

  <footer>
    <span>Generated by CostAnatomy v0.0.1 (Zero-Dependency Deterministic Engine)</span>
    <span>Basic Black &amp; White &middot; Single-File Offline Report</span>
  </footer>
</div>

<script id="costanatomy-runtime">
const BASE_DATA = {safe_json};
let state = JSON.parse(JSON.stringify(BASE_DATA));

function escHtml(str) {{
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}}

function round2(val) {{
  const n = Number(val);
  if (!Number.isFinite(n) || n === 0) return 0;
  const sign = n < 0 ? -1 : 1;
  return sign * Math.round((Math.abs(n) + 1e-12) * 100) / 100;
}}

function fmt(n) {{
  return Number(n).toLocaleString('en-US', {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
}}

function computeGraphState(curState) {{
  let runningNet = 0;
  let totalRecTax = 0;
  let totalMargins = 0;

  const computedStages = curState.stages.map((st) => {{
    let stageDirect = 0;
    const comps = st.components.map((c) => {{
      const grossQty = c.net_qty_per_unit * c.loss_multiplier;
      const cost = round2(grossQty * c.unit_cost_native * c.fx_rate);
      stageDirect = round2(stageDirect + cost);
      return {{ ...c, grossQty, cost }};
    }});

    let addersTotal = 0;
    const adders = (st.percentage_adders || []).map((a) => {{
      let base = stageDirect;
      if (a.basis === 'stage_total') base = round2(stageDirect + addersTotal);
      else if (a.basis === 'cumulative_cost') base = round2(runningNet + stageDirect + addersTotal);
      const amt = round2(base * a.pct);
      addersTotal = round2(addersTotal + amt);
      return {{ ...a, amt }};
    }});

    const preMargin = round2(stageDirect + addersTotal);
    let marginAmt = 0;
    if (st.margin && st.margin.pct > 0) {{
      let mbase = round2(runningNet + preMargin);
      if (st.margin.basis === 'stage_direct') mbase = stageDirect;
      else if (st.margin.basis === 'stage_total') mbase = preMargin;
      const rawM = st.margin.mode === 'markup'
        ? mbase * st.margin.pct
        : (mbase / (1 - st.margin.pct)) - mbase;
      marginAmt = round2(rawM);
      totalMargins = round2(totalMargins + marginAmt);
    }}

    let nonRecTax = 0;
    let recTax = 0;
    if (st.tax && st.tax.pct > 0) {{
      let tbase = round2(runningNet + preMargin + marginAmt);
      if (st.tax.basis === 'stage_direct') tbase = stageDirect;
      else if (st.tax.basis === 'stage_total') tbase = round2(preMargin + marginAmt);
      const tamt = round2(tbase * st.tax.pct);
      if (st.tax.recoverable) {{ recTax = tamt; totalRecTax = round2(totalRecTax + tamt); }}
      else {{ nonRecTax = tamt; }}
    }}

    const stageNet = round2(preMargin + marginAmt + nonRecTax);
    runningNet = round2(runningNet + stageNet);
    return {{ ...st, comps, adders, marginAmt, recTax, nonRecTax, stageNet, cumNet: runningNet }};
  }});

  return {{
    runningNet,
    totalRecTax,
    grossRate: round2(runningNet + totalRecTax),
    totalMargins,
    lowRate: round2(runningNet * (1 + curState.summary.confidence_band_low_pct / 100)),
    highRate: round2(runningNet * (1 + curState.summary.confidence_band_high_pct / 100)),
    computedStages,
  }};
}}

function recomputeAndRender() {{
  const cur = state.project.target_currency;
  const unit = state.project.item_unit;
  const res = computeGraphState(state);
  const {{ runningNet, totalRecTax, grossRate, totalMargins, lowRate, highRate, computedStages }} = res;

  document.getElementById('kpi-net').textContent = fmt(runningNet) + ' ' + cur;
  document.getElementById('kpi-gross').textContent = fmt(grossRate) + ' ' + cur;
  document.getElementById('kpi-tax').textContent = 'Recoverable Tax: ' + fmt(totalRecTax) + ' ' + cur;
  const mShare = runningNet > 0 ? (totalMargins / runningNet) * 100 : 0;
  document.getElementById('kpi-margins').textContent = mShare.toFixed(1) + '%';
  document.getElementById('kpi-margins-amt').textContent = fmt(totalMargins) + ' ' + cur + '/' + unit;
  document.getElementById('kpi-band').textContent = Math.round(lowRate).toLocaleString() + ' – ' + Math.round(highRate).toLocaleString();

  if (state.quote_check) {{
    const q = state.quote_check.quoted_unit_price;
    const vAmt = round2(q - runningNet);
    const vPct = runningNet > 0 ? (vAmt / runningNet) * 100 : 0;
    const elV = document.getElementById('kpi-variance');
    const elS = document.getElementById('kpi-variance-sub');
    if (elV) elV.textContent = (vPct >= 0 ? '+' : '') + vPct.toFixed(1) + '%';
    if (elS) elS.textContent = 'Quote ' + fmt(q) + ' vs Direct Cost ' + fmt(runningNet) + ' (' + (vAmt >= 0 ? '+' : '') + fmt(vAmt) + ')';
  }}

  const flowEl = document.getElementById('flow-container');
  flowEl.innerHTML = computedStages.map((st) => {{
    const share = runningNet > 0 ? (st.stageNet / runningNet) * 100 : 0;
    return `
      <div class="flow-row">
        <div class="step-num">#${{st.order}}</div>
        <div><strong>${{escHtml(st.name)}}</strong></div>
        <div class="meta">${{escHtml(st.actor)}}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${{Math.min(100, Math.max(1, share))}}%"></div></div>
        <div class="num"><strong>${{fmt(st.stageNet)}}</strong></div>
        <div class="num mono">${{share.toFixed(1)}}%</div>
      </div>`;
  }}).join('');

  const tbody = document.getElementById('dissection-body');
  let htmlRows = '';
  computedStages.forEach((st, sIdx) => {{
    htmlRows += `<tr class="stage-hdr"><td colspan="9">Stage ${{st.order}}: ${{escHtml(st.name)}} &mdash; ${{escHtml(st.actor)}}</td></tr>`;
    st.comps.forEach((c, cIdx) => {{
      const qtyDisp = c.net_qty_per_unit < 0.001 && c.net_qty_per_unit > 0
        ? c.net_qty_per_unit.toExponential(2)
        : c.net_qty_per_unit.toFixed(4);
      htmlRows += `
        <tr>
          <td>${{escHtml(c.name)}} <span class="meta">(${{escHtml(c.unit)}})</span></td>
          <td>${{escHtml(st.actor)}}</td>
          <td class="num">${{qtyDisp}}</td>
          <td class="num">${{c.loss_multiplier.toFixed(4)}}</td>
          <td class="num"><input class="edit-num" type="number" step="any" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{c.unit_cost_native}}"/></td>
          <td class="mono">${{escHtml(c.currency)}}</td>
          <td class="num">${{c.fx_rate.toFixed(4)}}</td>
          <td class="num">${{fmt(c.cost)}}</td>
          <td class="mono">${{escHtml(c.confidence)}}</td>
        </tr>`;
    }});
    st.adders.forEach((a) => {{
      htmlRows += `
        <tr>
          <td>${{escHtml(a.name)}} <span class="meta">(${{(a.pct*100).toFixed(1)}}% on ${{escHtml(a.basis)}})</span></td>
          <td>${{escHtml(st.actor)}}</td>
          <td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">&mdash;</td>
          <td class="mono">%</td><td class="num">&mdash;</td>
          <td class="num">${{fmt(a.amt)}}</td>
          <td class="mono">${{escHtml(a.confidence)}}</td>
        </tr>`;
    }});
    if (st.margin && st.margin.pct > 0) {{
      htmlRows += `
        <tr>
          <td>${{escHtml(st.margin.label)}} <span class="meta">(${{(st.margin.pct*100).toFixed(1)}}% ${{escHtml(st.margin.mode)}})</span></td>
          <td>${{escHtml(st.actor)}}</td>
          <td class="num">&mdash;</td><td class="num">&mdash;</td><td class="num">&mdash;</td>
          <td class="mono">%</td><td class="num">&mdash;</td>
          <td class="num">${{fmt(st.marginAmt)}}</td>
          <td class="mono">${{escHtml(st.margin.confidence)}}</td>
        </tr>`;
    }}
    htmlRows += `
      <tr class="stage-sub">
        <td colspan="7">Subtotal &mdash; ${{escHtml(st.name)}} (Cumulative: ${{fmt(st.cumNet)}} ${{escHtml(cur)}})</td>
        <td class="num">${{fmt(st.stageNet)}}</td>
        <td></td>
      </tr>`;
    if (st.recTax > 0) {{
      htmlRows += `
        <tr>
          <td colspan="7">${{escHtml(st.tax.name)}} (Recoverable &mdash; tracked separately)</td>
          <td class="num">${{fmt(st.recTax)}}</td>
          <td class="mono">${{escHtml(st.tax.confidence)}}</td>
        </tr>`;
    }}
  }});
  tbody.innerHTML = htmlRows;

  tbody.querySelectorAll('input.edit-num').forEach((inp) => {{
    inp.addEventListener('change', (e) => {{
      const sIdx = Number(e.target.dataset.s);
      const cIdx = Number(e.target.dataset.c);
      const val = parseFloat(e.target.value);
      if (Number.isFinite(val) && val >= 0) {{
        state.stages[sIdx].components[cIdx].unit_cost_native = val;
        recomputeAndRender();
      }}
    }});
  }});
}}

if (typeof document !== 'undefined') {{
  document.getElementById('btn-reset').addEventListener('click', () => {{
    state = JSON.parse(JSON.stringify(BASE_DATA));
    recomputeAndRender();
  }});
  recomputeAndRender();
}}
</script>
</body>
</html>
"""

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return out
