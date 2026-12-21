# Changelog

All notable changes to **CostAnatomy** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.0.1] - 2026-12-21

### Added
- Zero-dependency Pure Python 3 Standard Library deterministic Cost-Graph engine (`costanatomy/engine.py`) using `decimal.Decimal`.
- Direct-Cost-to-Asker calculation model (includes all upstream supply-chain actor margins; strictly excludes the Asker's own OH&P and isolates recoverable VAT).
- Compounding vs. additive waste/loss math, Margin vs. Markup separation, lump-sum amortization, cycle detection, Tornado sensitivity (`-10%`, `+10%`, `+20%`), and automated AACE 56R-08 confidence classification.
- Pure-stdlib native OOXML `.xlsx` exporter (`costanatomy/export_xlsx.py`) generating live Excel formulas in Basic Black & White layout without `openpyxl`.
- Single-file offline interactive Basic Black & White `.html` report exporter (`costanatomy/export_html.py`) and Markdown chat exporter (`costanatomy/export_chat.py`).
- Prompt-first AI Agent protocol (`SKILL.md`, `llms.txt`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) enforcing Smart Adaptive intake, Mandatory Approval Gate, Zero-Hardcode live web research, and Hard Math Lock.
- Light/dark vector Exploded Cross-Section brand assets (`assets/`), bilingual documentation (`README.md`, `README.ar.md`), end-to-end Curtain Wall examples (`examples/`), unit test suite (`tests/`), and dual-licensing files (`LICENSE`, `COMMERCIAL-LICENSE.md`, `CLA.md`).
