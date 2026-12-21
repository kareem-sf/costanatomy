# Contributing to CostAnatomy

Thank you for helping improve **CostAnatomy**.

## Engineering Standards
- **Zero External Dependencies:** Keep the core runtime (`costanatomy/`) strictly on the **Python 3.10+ Standard Library** (`dependencies = []`) so it runs on any fresh OS and inside locked AI sandboxes without `pip install`.
- **Zero Trade/Country Hardcoding:** Never hardcode country taxes, customs duties, or trade-specific prices inside Python. Keep `engine.py` 100% universal and math-only (`decimal.Decimal`).
- **Tests Required:** Run `python3 -m unittest discover -s tests -v` before opening a Pull Request.
- **Conventional Commits & PRs:** Use clear Conventional Commit messages (`feat:`, `fix:`, `docs:`, `test:`) and open a Pull Request against `main`.

## Contributor License Agreement (CLA)
Because CostAnatomy is dual-licensed (`PolyForm Noncommercial 1.0.0` + `Commercial License`), please read [CLA.md](CLA.md) and include the required sign-off line in your Pull Request description.
