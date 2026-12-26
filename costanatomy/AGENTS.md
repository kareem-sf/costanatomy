# `costanatomy/` Agent Instructions

Scoped rules for editing the core Python 3.10+ standard-library package (`dependencies = []`). Read root [`AGENTS.md`](../AGENTS.md) first.

## Module map

- `engine.py`: schema validation, topological DAG sort, Decimal cost evaluation, sensitivity, breakpoints, Cold-Eye verification.
- `_buildup.py`: 6 buildup types, `market_quotes` range/mean parsing, 6-pillar definitions, RTL/Bidi sanitizers, verification gate.
- `export_xlsx.py`: zero-dependency OOXML `.xlsx` generator (3 sheets, live Excel formulas, cached values).
- `export_html.py`: self-contained HTML5 report with embedded 24-decimal `BigInt` JS runtime, live `1/Q` scaling, and 3 site presets.
- `export_chat.py`: Bidi-proof Markdown step-by-step report (includes Execution Comparison; intentionally omits Quantity Breakpoints).
- `connectors.py`: HTTPS-only QS Mind client (15-min atomic disk cache) and FX connector (`open.er-api.com`).
- `__main__.py` & `__init__.py`: CLI entrypoint (`analyze`, `fx`, `qsmind`, `--version`) and single source of `__version__`.

## Core engine & math invariants (`engine.py`, `_buildup.py`)

- **Strict `Decimal` (`ROUND_HALF_UP`) only**: Never use float arithmetic in cost evaluation. Use `_d`, `_b`, `_s`, `_validate_source_url`, `_validate_iso_date`, and quantizers `_q2`, `_q4`, `_q12`. `_d` rejects `bool`, `NaN`/`Inf`, and `abs > 1e18`.
- **Quantization order**: Quantize each component `cost_target`, embedded input tax, percentage adder, stage margin, and stage tax with `_q2` BEFORE summing into stage/running totals. Use Hamilton largest-remainder (`_reconcile_shares_pct`) so shares sum to `100.0000%`.
- **Mandatory mirror (`_evaluate_core` <-> `_fast_net_cost`)**: `_fast_net_cost()` is a zero-allocation clone used by `_run_sensitivity()` and `_compute_quantity_breakpoints()`. Any change to buildup resolution, loss inheritance, discount/VAT normalization, adders, margin, or non-recoverable tax in `_evaluate_core()` MUST be mirrored identically in `_fast_net_cost()`.
- **DAG dominator rule**: When any stage sets non-empty `depends_on`, every stage using `basis="cumulative_cost"` (adder `pct != 0`, margin `pct > 0`, or tax `pct != 0`) must dominate all non-descendant stages (`_assert_dag_dominator_for_cumulative`). Preserve deterministic Kahn min-heap tie-breaking by `(order_index, sid)`.
- **Direct-Cost purity & fiscal symmetry**:
  - `project.allow_asker_margin = True` is unconditionally rejected.
  - `_actor_matches_asker()` strips parenthetical qualifiers, matches EN/AR Main Contractor synonyms, and excludes subcontractor markers when the Asker is not a subcontractor; `_adder_embeds_asker_ohp()` blocks smuggled OH&P.
  - Preserve multi-stage recoverable VAT double-counting rejection and bidirectional fiscal creditability symmetry.
  - Gross-rate fallback (`effective_recoverable_cash_tax = total_recoverable_tax if total_recoverable_tax > 0 else total_embedded_rec_input_tax`) MUST stay synced with `engine_counts_emb_rec_in_gross` in `export_xlsx.py` and `export_html.py`.
- **Loss, buildup & 6-pillar edge cases**:
  - Loss precedence: `comp.losses_pct` > `comp.loss_breakdown` > single comp loss > stage loss (stage inheritance applies ONLY to `cost_basis == "per_unit"` with `category in ("material", "consumable")`).
  - If `basis_unit` is omitted on a `buildup` component and `buildup.output_unit == eng_unit != item_unit`, `_buildup.py` auto-flips `basis_unit` to `"engineering"`.
  - Tagging ANY pillar (`1..6`) auto-activates `enforce_six_pillars_active`.
  - `execution_comparison` applies `project.direct_labor_social_insurance_pct` only to `category == "labor"` components excluding `buildup.type in ("worker_allowance", "overtime_shift")`.
  - Keep `STALE_VOLATILE_SOURCE` at `severity: "info"` in `engine.py` (grader applies benchmark penalty separately); keep `verification_gate["passed"]` ignoring `crew_productivity_buildup` while `strict_all_passed` requires all checks.

## Triple-surface parity & exporter gotchas (`export_*.py`)

- **0.00-penny parity**: Python `Decimal` (`ROUND_HALF_UP`), OOXML `ROUND(..., 2|4|12)`, and JS 24-decimal `BigInt` (`export_html.py`: `round2Scaled` with IEEE-754 `>=16384` ULP nudge, `q12Div`) must agree to `0.00` pennies on initial load and live edits.
- **Cross-file synced logic**: `PILLAR_DEFS`, `AACE_BANDS`, `AR_CURRENCY_LABELS`, `_UNIT_MAP_AR`, and `_UNIT_MAP_EN` are injected into `export_html.py` from `_buildup.py` / `engine.py` via `_safe_embed_json()` (single source of truth). Keep RTL sanitizers (`sanitize_rtl_text`, `wrap_rtl_math`) and component table routing aligned manually between Python (`_buildup.py` / `export_xlsx.py`) and JS (`export_html.py`).
- **OOXML (`export_xlsx.py`)**:
  - Preserve strict ECMA-376 XSD tag order in `workbook.xml` and `sheet*.xml` (with rows sorted strictly ascending by row index).
  - Every `<f>` formula cell MUST carry an accurate cached `<v>` value; chunk `SUM(...)` via `_chunked_sum()` (`<= 200` args/chunk); keep Sheet 1 anchor cells `$C$4` (BOQ qty) and `$G$4` (`engineering_to_boq_factor`); keep `_clean_sheet_name` (`<= 31` chars, no `"History"`).
  - Keep Sheet 3 `SUMIFS` sentinel tags (`CREW_MEMBER`, `SITE_HOURS`, `OT_PARAMS`, `TRACKED_SEPARATELY`) in column K so non-cost helper rows are never summed into confidence tiers.
  - **Evaluator string lock**: Do NOT rename Sheet 1 titles, Executive Summary metric labels, waterfall headers, or `"STAGE_SUBTOTAL"`/`"إجمالي المرحلة"` tags without updating `benchmarks/run_accuracy_and_defect_evals.py:_extract_summary_metrics()` in lockstep.
- **HTML (`export_html.py`)**:
  - Template is one Python f-string: double all literal CSS/JS braces (`{{`, `}}`).
  - `<script id="costanatomy-runtime">` is executed headless in Node.js V8 by tests; guard ALL DOM access with `typeof document !== 'undefined'` and preserve top-level symbols (`BASE_DATA`, `state`, `computeGraphState`, `computeLiveBreakpoints`, `applyRangeScenario`, `applySitePreset`, `syncComponentFromBuildup`, `escHtml`, `sanitizeRtlText`, `wrapRtlMath`).
- **Bidi, RTL & security**:
  - `detect_rtl_and_lang()` sets RTL when `language == "ar"` or any Arabic char exists; `wrap_rtl_math()` / `wrap_ltr_math()` forbid Arabic chars inside equations (RLM-guarded for RTL, unguarded for EN LTR).
  - `export_chat.py` intentionally omits Quantity Breakpoints (`"250%"` must not appear in Chat Markdown).
  - Preserve XML control-char stripping and `'us'` formula-injection `'` prefix (`export_xlsx.py`), JSON `<>&\u2028\u2029\u2014` escaping (`export_html.py`), Markdown escaping (`export_chat.py`), and `https://`-only clickable links.

## Connectors & CLI (`connectors.py`, `__main__.py`)

- Enforce HTTPS-only same-host redirects (loopback HTTP allowed only for `COSTANATOMY_QSMIND_BASE_URL`), `16 MiB` raw + decompressed gzip cap on QS Mind, `1 MiB` FX cap, bounded `/data/prices/search.json` (`query` required, `limit` `1..15`, `type`/`item_type` with `labor`->`labour`, `ksa`->`saudi`), optional local `COSTANATOMY_QSMIND_API_KEY` via `X-API-Key` (never leaked), 1-hour half-open circuit breaker ONLY on `403 {"error":"public_preview_ended"}` (silent web fallback without `fallback_url`; `429`/`401`/`502`-HTML stay transient), and strict regex validators.
- Preserve atomic `.json.gz` 15-min auth-scoped disk cache (`COSTANATOMY_QSMIND_CACHE_TTL`, `COSTANATOMY_QSMIND_CACHE_DIR`, `--no-cache`) and the unit-test hook (`urlopen.__module__ != "urllib.request"` bypasses `_STRICT_HTTPS_OPENER` and disables default temp cache/circuit disk files).
- Keep `_ensure_utf8_stdio()` for Windows `cp1252` Arabic safety, FX QS Mind primary + `open.er-api.com` fallback, and exit codes (`0` ok, `1` transient offline/unavailable/not_found, `2` validation/input/error).
- Remember Python 3.10/3.11 f-string compatibility: never put backslashes or matching quotes inside `{...}`.

## Fast iteration checks

```bash
python3 -m unittest tests.test_engine tests.test_exporters tests.test_cli_and_connectors -v
python3 benchmarks/run_accuracy_and_defect_evals.py
```

Run the full CI gate from root [`AGENTS.md`](../AGENTS.md) before finishing.
