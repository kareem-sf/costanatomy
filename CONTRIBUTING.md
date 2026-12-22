# Contributing to CostAnatomy

Thank you for helping improve **CostAnatomy**.

## Engineering Standards
- **Zero External Dependencies:** Keep the core runtime (`costanatomy/`) and offline skill builder (`scripts/build_skill_zip.py`) strictly on the **Python 3.10+ Standard Library** (`dependencies = []`) so CostAnatomy runs on any fresh OS and inside locked AI sandboxes without third-party packages.
- **Zero Trade/Country Hardcoding:** Never hardcode country taxes, customs duties, or trade-specific prices inside Python. Keep `engine.py` 100% universal and deterministic (`decimal.Decimal`).
- **Skill Mirror & Frontmatter Limit:** Keep `SKILL.md` and `skills/costanatomy/SKILL.md` byte-identical, with the YAML frontmatter `description` strictly `<= 200` characters for Claude, ChatGPT, and Gemini Skill uploader compatibility.
- **Verification Before Opening a PR:**
  ```bash
  python3 -m unittest -v
  python3 benchmarks/run_eitl_behavioral_evals.py
  python3 scripts/build_skill_zip.py
  ```
- **Conventional Commits & PRs:** Use clear Conventional Commit messages (`feat:`, `fix:`, `docs:`, `test:`) and open a Pull Request against `main`.

## Contributor License Agreement (CLA)
Because CostAnatomy is dual-licensed (`PolyForm Noncommercial 1.0.0` + `Commercial License`), please read [CLA.md](CLA.md) and check the required CLA sign-off box in your Pull Request description.
