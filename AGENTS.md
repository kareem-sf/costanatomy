# CostAnatomy Agent Instructions (`v0.0.1`)

## Mode router (check task intent first)

This repository has three clear entry modes. Pick one before responding:

0. **Mode 0 - Instant Setup Request** (user pastes `"Set up CostAnatomy from https://github.com/kareem-sf/costanatomy and read its skill."` or asks to install/load the skill):
   - Read [`SKILL.md`](SKILL.md) (`https://raw.githubusercontent.com/kareem-sf/costanatomy/main/SKILL.md`) in full.
   - If you have shell access, ensure `costanatomy --version` (`0.0.1`) works (installing via `python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip` if outside a checkout).
   - If you are in a browser chat sandbox without GitHub egress, give the user the direct 198 KB [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) link and tell them to drop it right into the chat (no settings menus).
   - Confirm in 2 crisp engineer-to-engineer lines that CostAnatomy is ready and invite their BOQ item (spec, quantity, role, city/country, optional quote).

1. **Mode A - BOQ / Cost-Cycle Dissection** (user asks to price, dissect, or analyze a construction BOQ item):
   - Read and follow [`SKILL.md`](SKILL.md) (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md), or `https://raw.githubusercontent.com/kareem-sf/costanatomy/main/SKILL.md` outside a checkout) before replying.
   - Enforce **Direct Cost** to Asker only (`project.asker_role`, default `"Main Contractor"`; include upstream actor margins only where not already embedded in price lists; exclude Asker OH&P, client selling price, and recoverable VAT).
   - Keep an engineer-to-engineer tone with zero coding jargon, raw file extensions, or em-dashes (`\u2014`). Present a clean Proposed Analysis Plan (Chat step-by-step calculations + Excel workbook + Interactive Web Page; hide scratch `.json`/`.md` mechanics) and wait for explicit **`Approve`** (or `موافق` / `اعتمد`) before executing.
   - Never hardcode country taxes, duties, or prices. Run a live Market Price Survey (QS Mind dynamically first for covered markets, then open web), record ranges (`market_quotes`) priced at exact arithmetic mean, enforce `"enforce_six_pillars": true` (`pillar: 1..6`), apply Hard Math Lock (no mental arithmetic; Bidi-proof RTL/LTR equations matching `--chat`), and resolve actionable Cold-Eye warnings in at most one correction pass.
   - Execution commands:
     - Bundled offline skill (`costanatomy-skill.zip`): `python3 scripts/costanatomy_run.py analyze <graph.json> [--xlsx out.xlsx] [--html out.html] [--json-out out.json] [--chat] [--no-sensitivity]`
     - Local checkout: `python3 -m costanatomy analyze <graph.json> ...` (optional live helpers: `qsmind summary`, `qsmind prices --country egypt --query "rebar"`, `qsmind dir`, `fx --base USD --target EGP`; add `--no-cache` to bypass 15-min cache)
     - External directory: `python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip`, then `costanatomy analyze ...`

2. **Mode B - Repository Development** (user asks to edit code, fix bugs, add tests, update docs, or release):
   - Skip the Mode A BOQ Approval Gate and non-jargon prose restrictions.
   - Follow the engineering, sync, and governance rules below, and read the scoped `AGENTS.md` in any directory you modify:
     - [`costanatomy/AGENTS.md`](costanatomy/AGENTS.md) - engine math, buildup resolution, exporters, connectors, CLI
     - [`benchmarks/AGENTS.md`](benchmarks/AGENTS.md) - declarative grader, parity/volatility/behavioral evals, scaling
     - [`tests/AGENTS.md`](tests/AGENTS.md) - stdlib `unittest` suite, fixture locks, mocking hooks

## Hard engineering invariants

- **Zero external runtime dependencies (`dependencies = []`)**: All `.py` files under `costanatomy/`, `benchmarks/`, `tests/`, and `scripts/` must import only Python 3.10+ standard library modules and intra-repo packages (verified by AST scan in `tests/test_packaging_and_skills.py` and `benchmarks/run_eitl_behavioral_evals.py`).
- **Python 3.10-3.14 + multi-OS parity**: CI tests Python 3.10-3.14 on Ubuntu and Python 3.12 on Windows (`PYTHONUTF8=1`). Never use PEP 701 f-string syntax (no backslashes or identical nested quotes inside `{...}`; bind locals first), escape literal `%` as `%%` in `argparse` help strings (Python 3.14), and avoid Python 3.11+-only stdlib APIs (`tomllib`, `datetime.UTC`, `StrEnum`, `Self`, `ExceptionGroup`).
- **Zero hardcoding**: Never hardcode country tax/social-insurance rates, customs duties, wages, or commodity prices in Python.

## Sync, packaging & version rules

- **`SKILL.md` byte parity**: `SKILL.md` and `skills/costanatomy/SKILL.md` must stay byte-identical with LF line endings (checked by CI, `scripts/build_skill_zip.py`, `test_packaging_and_skills.py`, and `run_eitl_behavioral_evals.py`).
- **Skill frontmatter & ZIP bounds**: Keep `SKILL.md` YAML `description:` at `<= 200` characters. `scripts/build_skill_zip.py` packs all `costanatomy/*.py`, `skills/costanatomy/SKILL.md`, `LICENSE`, `COMMERCIAL-LICENSE.md`, `NOTICE`, and `costanatomy_run.py` into `dist/costanatomy-skill.zip` (`<= 100` files, `<= 25 MB`).
- **Cross-agent manifests**: Keep `GEMINI.md` lean and end-user skill-focused (`gemini-extension.json` loads it globally). Keep `"Direct Cost"` and `"Approve"` present in `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, and `llms.txt` (asserted in `run_eitl_behavioral_evals.py`).
- **Version bump footprint (`0.0.1`)**: Update `costanatomy/__init__.py` (`__version__`), `pyproject.toml`, `.claude-plugin/plugin.json`, `gemini-extension.json`, `SKILL.md`, `skills/costanatomy/SKILL.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `llms.txt`, `README.md`, `README.ar.md`, `CHANGELOG.md`, `benchmarks/DATASET.md`, and suite headers in `benchmarks/*.py`.

## Governance, style & brand rules

- **Strict em-dash ban (`U+2014`)**: Never output em-dashes in code comments, docs, exporter outputs, or commit messages. Use commas, colons, parentheses, or ASCII hyphens (`-`).
- **Formatting & commits**: Follow `.editorconfig` (UTF-8, LF, final newline, trim trailing whitespace; 4 spaces / 120 cols for `*.py`, 2 spaces default) and Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- **CI attribution & legal guard (`.github/workflows/ci.yml`)**:
  - Commits whose author/committer name contains `Kareem Safwat` or equals `kareem-sf` must use an allowlisted email (`kareemsf1995@gmail.com`, `kareem@kareemsafwat.com`, `noreply@github.com`, or `<id>+kareem-sf@users.noreply.github.com`).
  - All 19 governance/skill files checked in `ci.yml` must remain present, use only allowlisted email domains (`kareemsafwat.com`, `gmail.com`, `users.noreply.github.com`, `github.com`, `example.com`), and keep `(https://kareemsafwat.com)` on copyright parentheticals.
  - Never alter verbatim PolyForm Noncommercial 1.0.0 terms in `LICENSE` or legal text in `COMMERCIAL-LICENSE.md`, `CLA.md`, `NOTICE`, or `TRADEMARKS.md`.
- **Brand identity (`assets/brand/README.md`)**: Keep the Approved #02 Folded C-A Monogram palette (`#11100E` Warm Charcoal, `#181614` Elevated Surface, `#FAF8F5` Warm Paper, `#D97757` Burnt Copper, `#C45C3A` Deep Terracotta, `#10B981` Self-Perform Emerald) consistent across `export_html.py`, `export_xlsx.py` (`STYLES_XML` and native OOXML BarChart), `assets/brand/`, and the 4 root `assets/*.svg` files (`<title>`, lockup `viewBox` width `>= 276`).

## Verification workflow

- While iterating, run the fast targeted tests listed in the directory's `AGENTS.md`.
- Never pass `--write-results` or overwrite committed artifacts under `benchmarks/results/` unless explicitly requested.
- Before finishing any repository change, run the full CI gate locally:

```bash
python3 scripts/build_skill_zip.py
python3 -m unittest -v
python3 benchmarks/run_eitl_behavioral_evals.py
python3 benchmarks/run_metamorphic_volatility_evals.py
python3 benchmarks/run_accuracy_and_defect_evals.py
python3 benchmarks/grade_submission.py --run-all
python3 benchmarks/run_benchmarks.py
```
