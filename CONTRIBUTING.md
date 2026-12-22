# Contributing to CostAnatomy

Thanks for helping improve CostAnatomy.

## Engineering standards

Keep the core package (`costanatomy/`) and offline skill builder (`scripts/build_skill_zip.py`) on the Python 3.10+ standard library only (`dependencies = []`). CostAnatomy must run on a fresh OS and inside offline AI sandboxes without third-party packages.

Never hardcode country tax rates, customs duties, or trade prices in Python. Keep `costanatomy/engine.py` universal and deterministic using `decimal.Decimal`.

Keep `SKILL.md` and `skills/costanatomy/SKILL.md` byte-identical. Keep the YAML frontmatter `description` in `SKILL.md` at or under 200 characters so ChatGPT, Claude, and Gemini skill uploaders accept the archive.

## Verification

Run these checks before opening a pull request:

```bash
python3 -m unittest -v
python3 benchmarks/run_eitl_behavioral_evals.py
python3 scripts/build_skill_zip.py
```

## Pull requests and CLA

Use Conventional Commit prefixes (`feat:`, `fix:`, `docs:`, `test:`) and open pull requests against `main`.

CostAnatomy is dual-licensed under PolyForm Noncommercial 1.0.0 and a Commercial License. Read [CLA.md](CLA.md) and check the CLA sign-off box in your pull request description before submitting.
