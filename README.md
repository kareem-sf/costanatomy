<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="250">
  </picture>
</p>

<p align="center">
  <strong>Exact BOQ Direct Cost build-ups inside ChatGPT, Claude, and Gemini with zero AI guessing.</strong>
</p>

<p align="center">
  <a href="https://github.com/kareem-sf/costanatomy/actions/workflows/ci.yml"><img src="https://github.com/kareem-sf/costanatomy/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  &nbsp;·&nbsp; <code>v0.0.1</code> &nbsp;·&nbsp; Works in <strong>ChatGPT, Claude &amp; Gemini</strong> &nbsp;·&nbsp; <a href="LICENSE">PolyForm Noncommercial 1.0.0</a>
</p>

<p align="center">
  <a href="https://kareemsafwat.com/costanatomy"><strong>Live Demo</strong></a> ·
  <a href="#quick-start"><strong>Quick Start</strong></a> ·
  <a href="https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip"><strong>Skill ZIP (v0.0.1)</strong></a> ·
  English | <a href="README.ar.md">العربية</a>
</p>

- **Tender build-ups:** Surveys live local prices & levies, then computes exact 6-pillar Direct Cost after `Approve`.
- **Quote audits:** Isolates upstream margins & VAT; checks local market ranges and 25% / 100% / 250% scale.
- **Ready deliverables:** Exports a live-formula QS Excel workbook, interactive EN/AR report, and chat equations.

> **Start in one prompt:** Paste this into **ChatGPT, Claude, Gemini, Cursor, or Antigravity** and let your agent handle everything:
>
> ```text
> Set up CostAnatomy from https://github.com/kareem-sf/costanatomy and read its skill.
> ```

<p align="center">
  <a href="https://kareemsafwat.com/costanatomy">
    <img src="assets/report_preview.png" alt="CostAnatomy interactive HTML report preview showing 13,889.44 EGP/m2 Net Direct Cost for a turnkey thermal-break stick curtain wall in New Cairo" width="860">
  </a>
  <br>
  <sub>Live interactive reports at <a href="https://kareemsafwat.com/costanatomy">kareemsafwat.com/costanatomy</a>: New Cairo Stick Curtain Wall (<strong>13,889.44 EGP/m2</strong>) and New Admin. Capital 10 cm Plain Concrete (<strong>407.87 EGP/m2</strong> / <strong>4,078.70 EGP/m3</strong>).</sub>
</p>

## Verified live examples

Explore both full interactive reports and live price sliders at [kareemsafwat.com/costanatomy](https://kareemsafwat.com/costanatomy):

| Case (Egypt · Main Contractor) | Net Direct Cost | Recoverable 14% VAT | Gross Cash Outlay | Local Market Envelope |
| :--- | :---: | :---: | :---: | :---: |
| **Stick Curtain Wall** (New Cairo · 1,500 m2 · 6063-T6 PVDF + Low-E Argon DGU) | **13,889.44 EGP/m2** (20,834,160.00 EGP) | 1,944.52 EGP/m2 | 15,833.96 EGP/m2 | 11,500 to 16,500 EGP/m2 |
| **10 cm Plain Concrete Blinding** (New Admin. Capital · 1,000 m2 / 100 m3) | **407.87 EGP/m2** (**4,078.70 EGP/m3**) | 57.10 EGP/m2 | 464.97 EGP/m2 | 350 to 490 EGP/m2 |

<sub>Curtain wall breakdown spans 6 stages and 6 engineering pillars from aluminum billet and float glass to site glazing, including 1,488.15 EGP/m2 upstream facade-subcontractor margin. Both runs exclude Main Contractor OH&P and isolate recoverable VAT.</sub>

## Quick start

Paste one plain-text line into your AI agent (**ChatGPT, Claude, Gemini, Cursor, or Antigravity**) and let it set up CostAnatomy for you:

```text
Set up CostAnatomy from https://github.com/kareem-sf/costanatomy and read its skill.
```

1. **Desktop & agentic tools (Cursor, Antigravity, Claude Code, Codex, Gemini CLI):** Your agent reads [`llms.txt`](llms.txt) and [`SKILL.md`](SKILL.md), installs the zero-dependency engine automatically, and confirms it is ready.
2. **Browser chat (ChatGPT Web, Claude Web, Gemini Web):** Your agent reads the skill instructions immediately and hands you the single 167 KB [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) (`v0.0.1`) file so you can drop it straight into the chat without hunting through nested settings menus.
3. **Describe your BOQ item** in English or Arabic:
   > Dissect 1,500 m2 of turnkey thermal-break stick curtain wall (55 mm 6063-T6 PVDF aluminum + 6+12+6 mm Low-E Argon tempered DGU) in New Cairo for me as a Main Contractor. Show your plan and wait for my Approve before running.

Your agent surveys live local prices, presents a clear engineering plan, waits for your `Approve`, and returns your 3-sheet live-formula Excel workbook, interactive report, and step-by-step chat equations.

## Boundaries

- Models **one BOQ item per run**, not full multi-trade tender summaries.
- Stops at **Net Direct Cost** to your role: excludes your own company overhead and profit and keeps recoverable VAT separate.
- Ships **no fixed price book or tax table**: your assistant surveys live local material prices (pricing verified market ranges at their arithmetic mean), statutory rules, and exchange rates globally before running exact offline calculations.

<details>
<summary>For developers (Python CLI)</summary>

Requires Python 3.10+ with zero external dependencies (`decimal.Decimal` arithmetic, 100% Python stdlib). An optional permissive-licensed Rust accelerator (`crates/costanatomy-core` + `crates/costanatomy-py` via `maturin`) speeds up batch sensitivity sweeps and multi-thousand-component workbooks while preserving `0.00`-minor-unit parity with the pure-Python engine.

**Install directly:**

```bash
python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
```

**Coding agents (Cursor, Antigravity, Claude Code, Codex, or Gemini CLI):**

> Read `https://github.com/kareem-sf/costanatomy` (`llms.txt` and `SKILL.md`), install or run CostAnatomy, and dissect this BOQ item to my Direct Cost: [item, spec, role, city/country, quantity, optional quote]. Show your plan and wait for my Approve before running.

**Run from a local clone:**

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

python3 -m costanatomy analyze examples/plain_concrete_nac_egypt.json \
  --xlsx out/plain_concrete_nac.xlsx --html out/plain_concrete_nac.html --chat
python3 -m costanatomy analyze examples/curtain_wall_egypt.json \
  --xlsx out/curtain_wall.xlsx --html out/curtain_wall.html --chat
python3 -m costanatomy qsmind summary
python3 -m costanatomy fx --base USD --target EGP
python3 -m unittest
```

**Reference and maintainer links:**

- [`llms.txt`](llms.txt): machine-readable repository index.
- [`SKILL.md`](SKILL.md): skill workflow and canonical Cost Graph schema (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md)).
- [`benchmarks/DATASET.md`](benchmarks/DATASET.md): 36-task, 12-country evaluation suite and parity checks.
- [`assets/brand/README.md`](assets/brand/README.md): brand mark, warm palette, and SVG/PNG assets.
- [`scripts/build_skill_zip.py`](scripts/build_skill_zip.py): builds self-contained `dist/costanatomy-skill.zip`.
- [`CHANGELOG.md`](CHANGELOG.md): release notes and `v0.0.1` SHA256 checksum.

</details>

## License

CostAnatomy is source-available (not OSI Open Source); every formula and script is public to inspect.

| Usage | License | Cost |
| :--- | :--- | :--- |
| Personal study, students, public research, schools, charitable non-profits, government | [PolyForm Noncommercial 1.0.0](LICENSE) | Free |
| Work, freelancers and sole proprietors billing clients, companies, commercial AI workflows | [Commercial License](COMMERCIAL-LICENSE.md) | Paid |

See [NOTICE](NOTICE), [TRADEMARKS.md](TRADEMARKS.md), [CLA.md](CLA.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md). Built by Kareem Safwat ([kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)).
