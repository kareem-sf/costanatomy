# Changelog

All notable changes to CostAnatomy are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.1] - 2026-12-22

### Added

- Deterministic Cost Graph engine (`costanatomy/engine.py`) built on Python 3.10+ standard library only (`dependencies = []`) using `decimal.Decimal`.
- Direct-Cost-to-Asker waterfall model covering upstream actor margins while excluding the asker's own overhead and profit and isolating recoverable VAT.
- Supply-chain math primitives: compounding and additive loss rates, stage-level `loss_rate` inheritance, `conversion_multiplier`, `commercial_discount_pct`, `includes_tax_pct`, `tax_recoverable`, `delivery_basis`, `source_tier`, Margin vs. Markup separation, and `lump_sum_amortized` `1/Q` quantity scaling.
- Directed acyclic graph cycle detection, topological dominator validation for `cumulative_cost` stages, and bidirectional tax-regime creditability symmetry checks.
- Diagnostic and risk tooling: Tornado sensitivity (`-10%`, `+10%`, `+20%`), AACE RP 56R-08 estimate classification, AACE RP 31R-03 and RP 110R-20 market triangulation (`optional_market_reference_range`), `ratio_to_driver` checks, and 20+ Cold-Eye engineering self-audit rules.
- Optional online FX reference helper (`costanatomy/connectors.py`, `costanatomy fx`) querying `open.er-api.com` over HTTPS with bounded reads and offline fallback.
- Pure-stdlib native OOXML Excel exporter (`costanatomy/export_xlsx.py`) in classic black-and-white with live formulas.
- Offline interactive HTML exporter (`costanatomy/export_html.py`) using the warm editorial palette (`#FAF9F5` / `#141413` / `#C96442`), live unit-cost and amortization editing, and `0.00`-penny parity with Python `Decimal` and Excel.
- Sanitized Markdown chat exporter (`costanatomy/export_chat.py`).
- Offline Agent Skill archive builder (`scripts/build_skill_zip.py` producing `dist/costanatomy-skill.zip`, ~68 KB) plus agent instructions (`SKILL.md`, `skills/costanatomy/SKILL.md`, `llms.txt`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.claude-plugin/plugin.json`, `gemini-extension.json`).
- Multi-market evaluation suite (`benchmarks/`) with 36 BOQ tasks and reference graphs across 12 countries, declarative `snapshot` and `live` rubric grading, 20 adversarial trap tests, volatility checks, triple-surface parity checks, and 2,000-component scaling tests.
- Sliced C-Section warm editorial brand kit (`assets/brand/`), report preview (`assets/report_preview.png`), bilingual docs (`README.md`, `README.ar.md`), end-to-end examples (`examples/`), CI and release workflows (`.github/workflows/`), PEP 639 packaging (`pyproject.toml`, `MANIFEST.in`), unit tests (`tests/`), and dual-licensing files (`LICENSE`, `COMMERCIAL-LICENSE.md`, `NOTICE`, `TRADEMARKS.md`, `CLA.md`).
