# `tests/` Agent Instructions

Scoped rules for the pure-stdlib unit test suite (`unittest`). Read root [`AGENTS.md`](../AGENTS.md) first.

## Test suite inventory

- `test_engine.py`: Decimal math, loss precedence/inheritance, `taxes` alias, DAG dominator, Rule #1 synonyms & fiscal symmetry, adaptive `price_tax_basis`, 6-pillar completeness, `execution_comparison`, `quantity_breakpoints`, and all shipped `examples/*.json`.
- `test_exporters.py`: ECMA-376 OOXML XSD tag order & `<v>` formula parity across all 3 sheets, chunked `SUM` (>255 stages), formula-injection/XML/XSS security, Bidi/RTL equation isolation, SVG brand asset checks, Chat breakpoints omission, and headless Node.js HTML runtime/preset checks.
- `test_cli_and_connectors.py`: HTTPS/SSRF redirect & base-URL guards, 1 MiB FX / 16 MiB gzip-bomb caps, Windows `cp1252` stdio safety, CLI exit codes (`0`/`1`/`2`), QS Mind + FX fallback, Arabic URL selection, IQR outlier stats, and 15-min disk cache behavior.
- `test_packaging_and_skills.py`: `SKILL.md` byte parity, `<= 200`-char frontmatter `description`, verbatim PolyForm `LICENSE` clauses, `.claude-plugin/plugin.json`, air-gapped `costanatomy-skill.zip` build & execution, repo-wide AST stdlib-only check, and declarative grader smoke checks.

## Hard test suite invariants

- **100% Python 3.10+ stdlib `unittest` only**: Never import `pytest`, `requests`, `openpyxl`, or any third-party package in `tests/`. Both `test_packaging_and_skills.py` and `benchmarks/run_eitl_behavioral_evals.py` scan `tests/*.py` via AST and fail on non-stdlib imports.
- **Sdist portability (`benchmarks/` may be absent)**: `MANIFEST.in` ships `tests/` in the source distribution without `benchmarks/`. Any import from `benchmarks` MUST be wrapped in `try/except ModuleNotFoundError` and gated with `@unittest.skipUnless(HAS_BENCHMARKS, ...)` (follow `test_packaging_and_skills.py` and `test_exporters.py`).
- **Python 3.10-3.13 & Windows compatibility**: Avoid PEP 701 f-strings (no backslashes/nested identical quotes inside `{...}`), pass explicit `encoding="utf-8"` on file I/O, and use `tempfile.TemporaryDirectory()` for temp outputs (closed cleanly before exit on Windows).

## Hardcoded fixture & asset locks

- **Shipped examples (`test_engine.py`)**: Asserts `len(examples/*.json) == 4` and requires EVERY example to evaluate with `diagnostics == []`, `verification_gate["strict_all_passed"] == True`, `unsourced_component_ids == []`, `len(pillar_summary) == 6`, non-None `execution_comparison`, and breakpoints `[0.25, 1.0, 2.5]`. Adding an example or emitting a new warning on an existing example will fail this gate (and `benchmarks/run_accuracy_and_defect_evals.py`).
- **Brand SVGs (`test_exporters.py`)**: Asserts `len(assets/*.svg) == 4`, `<title>` present on each, and lockup `viewBox` width `>= 276.0`.
- **OOXML & Bidi assertions (`test_exporters.py`)**:
  - `_assert_valid_ooxml_zip()` checks exact ECMA-376 child tag ordering in `workbook.xml` and every `sheet*.xml`, plus cached `<v>` values matching live formula evaluation within `0.02`.
  - Bidi test asserts every rendered equation matches `^[0-9.,+\-×÷=%()\[\] ]+$`, RTL Chat code spans are RLM-wrapped with zero LRM and zero Arabic, EN LTR spans have zero RLM, forbidden mixed slashes (`EGP/م`, `42.5/م`, `م3/day`, `م³/day`) and `\u2014` never appear, and Chat omits `"250%"`.
- **Headless Node.js tests**: Guard any Node.js execution check cleanly when `node` is unavailable on `PATH`, and test `<script id="costanatomy-runtime">` without assuming a browser `document`.

## Network & cache isolation (`test_cli_and_connectors.py`)

- Tests must NEVER touch the live internet. Patch `urllib.request.urlopen` (when `urlopen.__module__ != "urllib.request"`, `connectors.py` automatically bypasses `_STRICT_HTTPS_OPENER` and disables the default temp disk cache to avoid cross-test pollution).
- When testing disk caching (`COSTANATOMY_QSMIND_CACHE_DIR`, `COSTANATOMY_QSMIND_CACHE_TTL`, `COSTANATOMY_QSMIND_BASE_URL`), always isolate paths inside `tempfile.TemporaryDirectory()` and restore `os.environ` in `try/finally` or `patch.dict`.

## Running tests

```bash
# Fast targeted runs
python3 -m unittest tests.test_engine -v
python3 -m unittest tests.test_exporters -v
python3 -m unittest tests.test_cli_and_connectors -v
python3 -m unittest tests.test_packaging_and_skills -v

# Full unit suite
python3 -m unittest -v
```

Run the full CI gate from root [`AGENTS.md`](../AGENTS.md) before finishing.
