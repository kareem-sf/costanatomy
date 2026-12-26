# Contributing to CostAnatomy

Thanks for helping improve CostAnatomy.

## Engineering standards

- **Zero external dependencies**: Keep `costanatomy/`, `benchmarks/`, `tests/`, and `scripts/` on the Python 3.10+ standard library only (`dependencies = []`). CostAnatomy must run on a fresh OS and inside offline AI sandboxes without third-party packages.
- **Python 3.10-3.14 + multi-OS compatibility**: Avoid PEP 701 f-string syntax (no backslashes or matching nested quotes inside `{...}` expressions), escape literal `%` as `%%` in `argparse` help strings (Python 3.14), and avoid Python 3.11+-only stdlib APIs (`tomllib`, `datetime.UTC`, `StrEnum`, `Self`, `ExceptionGroup`).
- **Zero hardcoding**: Never hardcode country tax rates, social insurance rates, customs duties, wages, or commodity prices in Python. Keep `costanatomy/engine.py` universal and deterministic using `decimal.Decimal` (`ROUND_HALF_UP`).
- **Skill parity and archive limits**: Keep `SKILL.md` and `skills/costanatomy/SKILL.md` byte-identical (LF line endings), and keep the YAML frontmatter `description` in `SKILL.md` at or under 200 characters so ChatGPT, Claude, and Gemini skill uploaders accept `dist/costanatomy-skill.zip`.
- **Style and formatting**: Follow `.editorconfig` (UTF-8, LF, final newline, trim trailing whitespace) and do not use em-dashes (`U+2014`) in docs, comments, exporter outputs, or commit messages.
- **Scoped agent instructions**: If you use coding agents or want detailed directory invariants (OOXML tag order, triple-surface parity, declarative grader rules, and fixture locks), read [`AGENTS.md`](AGENTS.md) and the scoped guides in [`costanatomy/AGENTS.md`](costanatomy/AGENTS.md), [`benchmarks/AGENTS.md`](benchmarks/AGENTS.md), and [`tests/AGENTS.md`](tests/AGENTS.md).

## Verification

Run the full CI verification gate before opening a pull request (all benchmark scripts are read-only by default; do not pass `--write-results` unless explicitly updating committed benchmark artifacts):

```bash
python3 scripts/build_skill_zip.py
python3 -m unittest -v
python3 benchmarks/run_eitl_behavioral_evals.py
python3 benchmarks/run_metamorphic_volatility_evals.py
python3 benchmarks/run_accuracy_and_defect_evals.py
python3 benchmarks/grade_submission.py --run-all
python3 benchmarks/run_benchmarks.py
```

## Pull requests and CLA

Use Conventional Commit prefixes (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) and open pull requests against `main`.

CostAnatomy is dual-licensed under PolyForm Noncommercial 1.0.0 and a Commercial License. Read [CLA.md](CLA.md) and check the CLA sign-off box in your pull request description before submitting.
