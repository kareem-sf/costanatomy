@AGENTS.md

# CostAnatomy Claude Instructions (`v0.0.1`)

This file delegates shared routing, engineering invariants, and verification commands to [`AGENTS.md`](AGENTS.md) above.

## Claude plugin and skill execution summary

- The Claude plugin manifest ([`.claude-plugin/plugin.json`](.claude-plugin/plugin.json)) loads [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md) (byte-identical mirror of [`SKILL.md`](SKILL.md)).
- For BOQ cost-cycle dissections (Claude Web/Desktop via `costanatomy-skill.zip` or Claude Code):
  - Enforce **Direct Cost** to Asker only (`project.asker_role`, default `"Main Contractor"`; exclude Asker OH&P, client selling price, and recoverable VAT).
  - Present a concise Proposed Analysis Plan without coding jargon, raw file extensions, or em-dashes (`\u2014`), and wait for explicit **`Approve`** (or `موافق` / `اعتمد`) before running the engine.
  - Execute `python3 scripts/costanatomy_run.py analyze <graph.json> ...` in bundled offline skill mode, `python3 -m costanatomy analyze <graph.json> ...` inside a repository checkout, or `costanatomy analyze <graph.json> ...` after `python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip`.
- For repository development inside a local checkout, follow Mode B in [`AGENTS.md`](AGENTS.md) and the scoped `AGENTS.md` files under `costanatomy/`, `benchmarks/`, and `tests/`.
