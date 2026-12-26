# Changelog

All notable changes to CostAnatomy are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.1] - 2026-12-26

### Added

- Dual-mode root `AGENTS.md` (separating BOQ cost-dissection skill execution from repository development) and scoped `AGENTS.md` files for `costanatomy/`, `benchmarks/`, and `tests/`.
- Bounded QS Mind price search (`/data/prices/search.json`, required `query`, `limit` 1..15, `--type`/`--item-type` normalizing `labor` to `labour`, `ksa` alias), optional local `COSTANATOMY_QSMIND_API_KEY` (`X-API-Key` with auth-scoped local disk cache), 1-hour half-open circuit breaker exclusively on `403 {"error":"public_preview_ended"}` with silent web fallback, and Egyptian construction unit synonym normalization across `price_stats_by_unit` and exporters.
- Dedicated GitHub Pages landing site and interactive demos workflow (`.github/workflows/pages.yml` serving `https://costanatomy.kareemsafwat.com` with `v0.0.1` skill ZIP + SHA256 and two live demos).
- Python 3.14 support and CI matrix coverage (`3.10`-`3.14` Ubuntu + `3.12` Windows).
- Unit tests locking HTML-injected lookup tables, bounded QS Mind search, `X-API-Key` isolation, 1-hour half-open circuit breaker, unit normalization, and overtime exclusion from permanent-labor social insurance.
- Deterministic Cost Graph engine (`costanatomy/engine.py`, `costanatomy/_buildup.py`) built on Python 3.10+ standard library only (`dependencies = []`) using `decimal.Decimal`.
- Direct-Cost-to-Asker waterfall model covering upstream actor margins while excluding the asker's own overhead and profit and isolating recoverable VAT.
- 6-Pillar "Every-Pound" First-Principles Rate Build-Up (`enforce_six_pillars`, `pillar: 1..6`):
  - Pillar 1: Core materials, `freight_trip` haulage (`trip_cost / payload_capacity`), site unloading/handling, and itemized physical `loss_breakdown`.
  - Pillar 2: Explicit trade fixings, fasteners, and joint accessories.
  - Pillar 3: `equipment_productivity` execution plant, shuttering `reuses`, curing water, lab QC testing, gear mobilization, and explicit zeroable commercial batch-plant / factory fixed overhead for L3 reconciliation.
  - Pillar 4: `crew_productivity` with `site_hours` productive efficiency factor (`paid_shift_hours / net_productive_hours`) and `worker_allowance` burden (shared housing + utilities, daily crew shuttle, meals/water, PPE/hand tools).
  - Pillar 5: `overtime_shift` off-hours continuation, night lighting, direct foreman supervision, and surveying.
  - Pillar 6: Statutory levies (excluding withholding-tax advances), retention/progress-billing financing, subcontractor margin, and isolated recoverable output VAT.
- Market Price Survey Range & Arithmetic Mean pricing (`market_quotes` with automatic min/max range recording and exact arithmetic mean pricing) plus bounded single-pass Verification Gate (`verification_gate`).
- Side-by-side Execution Method Comparison (Labor-Only Subcontractor vs. In-House Direct Labor) driven by live-surveyed `project.direct_labor_social_insurance_pct` applied to permanent base crew wages only (excluding `worker_allowance` and incidental `overtime_shift`), rendered across Chat (Section 4), Excel (Sheet 1 Table E with editable blue `%` cell and live formulas), and the Interactive Web Page.
- Economies-of-Scale Quantity Breakpoints (`25%`, `100%`, `250%` of BOQ quantity) calculated deterministically by the engine and rendered with live `1/Q` formulas in Excel Sheet 3 and live interactive recalculation in the Web Page.
- Interactive Web Page (`costanatomy/export_html.py`) with minimalist warm editorial palette (`#FAF9F5` / `#141413` / `#C96442`), System/Light/Dark modes, automatic Arabic/Mixed RTL and English LTR layouts, Bidi-proof right-to-left math isolation (`wrap_rtl_math`), 3 one-click Site-Type Presets (Remote Site / In-City / Urban Site), live editing, and `0.00`-penny parity with Python `Decimal` and Excel.
- Pure-stdlib native ECMA-376 OOXML 3-sheet QS Rate Build-Up Excel workbook exporter (`costanatomy/export_xlsx.py`) with live formulas, cached values, financial color coding, Arabic RTL / English LTR sheet views, and strict XSD element ordering (`<bookViews>` -> `<sheets>` -> `<calcPr>`, `<dimension>`, and frozen-pane `<selection>`).
- Sanitized Bidi-proof step-by-step Markdown chat exporter (`costanatomy/export_chat.py`).
- Four full 6-pillar reference examples in `examples/` (`curtain_wall_egypt.json`, `plain_concrete_abouzabal_egypt.json`, `plain_concrete_nac_egypt.json`, `sah_5209_single_8m_egypt.json`) with dry-rental + separate-fuel phrasing and verified deep source URLs.
- Offline Agent Skill archive builder (`scripts/build_skill_zip.py` producing `dist/costanatomy-skill.zip`) plus agent instructions (`SKILL.md`, `skills/costanatomy/SKILL.md`, `llms.txt`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.claude-plugin/plugin.json`, `gemini-extension.json`).
- Multi-market evaluation suite (`benchmarks/`) with 36 BOQ tasks and reference graphs across 12 countries, declarative `snapshot` and `live` rubric grading, 21 adversarial trap tests, volatility checks, triple-surface parity checks, and 2,000-component scaling tests.
- Sliced C-Section warm editorial brand kit (`assets/brand/`), report preview (`assets/report_preview.png`), bilingual docs (`README.md`, `README.ar.md`), CI and release workflows (`.github/workflows/`), PEP 639 packaging (`pyproject.toml`, `MANIFEST.in`), unit tests (`tests/`), and dual-licensing files (`LICENSE`, `COMMERCIAL-LICENSE.md`, `NOTICE`, `TRADEMARKS.md`, `CLA.md`).

### Fixed

- Escaped literal `%` in `--no-sensitivity` CLI help text (`costanatomy/__main__.py`) for Python 3.14 `argparse` compatibility.
- Fixed Python 3.10/3.11 f-string compatibility in `costanatomy/export_xlsx.py` and single-source lookup table injection in `costanatomy/export_html.py`.
- Removed withholding-tax differentials from Direct Cost guidance, excluded incidental `overtime_shift` from the permanent-labor social insurance base, clarified dry-rental + separate-fuel labels in concrete examples, and fixed broken 404 category URLs in `SKILL.md` (`cement-gypsum`, `site-workmanship`) and homepage source URLs in examples.
