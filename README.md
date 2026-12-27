<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="250">
  </picture>
</p>

<p align="center">
  <strong>Dissect any construction BOQ item to exact Net Direct Cost with zero AI mental math.</strong>
</p>

<p align="center">
  <a href="https://github.com/kareem-sf/costanatomy/actions/workflows/ci.yml"><img src="https://github.com/kareem-sf/costanatomy/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/kareem-sf/costanatomy/releases/tag/v0.0.1"><img src="https://img.shields.io/badge/release-v0.0.1-C96442" alt="Release v0.0.1"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B%20%7C%20zero%20deps-141413" alt="Python 3.10+ zero dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-6E6A61" alt="PolyForm Noncommercial 1.0.0"></a>
</p>

<p align="center">
  <a href="https://kareemsafwat.com/costanatomy"><strong>Live Demo</strong></a> ·
  <a href="https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip"><strong>Download Skill ZIP (v0.0.1)</strong></a> ·
  <a href="#10-second-setup"><strong>10-Second Setup</strong></a> ·
  English | <a href="README.ar.md">العربية</a>
</p>

- **Tender build-ups:** Surveys live local prices & levies, then computes 6-pillar Direct Cost via `Decimal`.
- **Quote audits:** Isolates upstream margins & VAT; checks market ranges and 25% / 100% / 250% scale.
- **Instant exports:** Builds a live-formula QS Excel, EN/AR interactive report, and chat equations in one run.

**Try in 10 seconds:** [live demo](https://kareemsafwat.com/costanatomy) · upload [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) to ChatGPT / Claude / Gemini · or install CLI:

```bash
python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
```

<p align="center">
  <a href="https://kareemsafwat.com/costanatomy">
    <img src="assets/report_preview.png" alt="CostAnatomy interactive HTML report preview showing 13,889.44 EGP/m2 Net Direct Cost for a turnkey thermal-break stick curtain wall in New Cairo" width="860">
  </a>
  <br>
  <sub>Live interactive reports at <a href="https://kareemsafwat.com/costanatomy">kareemsafwat.com/costanatomy</a>: New Cairo Stick Curtain Wall (<strong>13,889.44 EGP/m2</strong>) and New Admin. Capital 10 cm Plain Concrete (<strong>407.87 EGP/m2</strong> / <strong>4,078.70 EGP/m3</strong>).</sub>
</p>

## Verified live examples

Both verified runs, interactive sliders, and the `v0.0.1` SHA256 checksum are live at [kareemsafwat.com/costanatomy](https://kareemsafwat.com/costanatomy):

| Case (Egypt · Main Contractor) | Net Direct Cost | Recoverable 14% VAT | Gross Cash Outlay | Local Market Envelope |
| :--- | :---: | :---: | :---: | :---: |
| **Stick Curtain Wall** (New Cairo · 1,500 m2 · 6063-T6 PVDF + Low-E Argon DGU) | **13,889.44 EGP/m2** (20,834,160.00 EGP) | 1,944.52 EGP/m2 | 15,833.96 EGP/m2 | 11,500 to 16,500 EGP/m2 |
| **10 cm Plain Concrete Blinding** (New Admin. Capital · 1,000 m2 / 100 m3) | **407.87 EGP/m2** (**4,078.70 EGP/m3**) | 57.10 EGP/m2 | 464.97 EGP/m2 | 350 to 490 EGP/m2 |

<sub>Curtain wall breakdown spans 6 stages and 6 engineering pillars from aluminum billet and float glass to site glazing, including 1,488.15 EGP/m2 upstream facade-subcontractor margin. Both runs exclude Main Contractor OH&P and isolate recoverable VAT.</sub>

## 10-second setup

### ChatGPT, Claude, or Gemini (web and desktop)

Consumer chat apps run Python inside an offline sandbox. Download [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) (zero external dependencies, keep it zipped) and upload it once (or attach it as a Project file if your account has no Skills tab yet):

- **Claude** (all plans, including Free): `Settings -> Capabilities -> Code execution`, then `Customize -> Skills -> + -> Upload a skill`.
- **ChatGPT** (Plus, Pro, Team, or Enterprise): `Sidebar -> Plugins -> Skills -> Add -> Upload from your computer`.
- **Gemini** (Web or Enterprise): `Skills -> + -> Upload skill`.

Ask in plain language:
> Dissect 1,500 m2 of turnkey thermal-break stick curtain wall (55 mm 6063-T6 PVDF aluminum + 6+12+6 mm Low-E Argon tempered DGU) in New Cairo for me as a Main Contractor. Show your plan and wait for my Approve before running.

### Cursor, Antigravity, Claude Code, Codex, or Gemini CLI

Local coding agents can install and run the CLI directly. Paste one prompt:

> Read `https://github.com/kareem-sf/costanatomy` (`llms.txt` and `SKILL.md`), install or run CostAnatomy, and dissect this BOQ item to my Direct Cost: [item, spec, role, city/country, quantity, optional quote]. Show your plan and wait for my Approve before running.

### Run locally

Requires Python 3.10+ with zero third-party packages:

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

python3 -m costanatomy analyze examples/plain_concrete_nac_egypt.json \
  --xlsx out/plain_concrete_nac.xlsx --html out/plain_concrete_nac.html --chat
python3 -m costanatomy analyze examples/curtain_wall_egypt.json \
  --xlsx out/curtain_wall.xlsx --html out/curtain_wall.html --chat
python3 -m costanatomy fx --base USD --target EGP
python3 -m unittest
```

## Boundaries

- Models **one BOQ item per run**, not full multi-trade tender summaries.
- Stops at **Net Direct Cost** to your role: excludes your own company overhead and profit and keeps recoverable VAT separate.
- Ships **no built-in price book or tax table**: the assistant surveys live local material prices (recording verified market ranges and pricing at the arithmetic mean), statutory rules, and exchange rates globally before running the deterministic Python engine.

<details>
<summary>Reference and maintainer links</summary>

- [`llms.txt`](llms.txt): machine-readable repository index.
- [`SKILL.md`](SKILL.md): skill workflow and canonical Cost Graph schema (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md)).
- [`benchmarks/DATASET.md`](benchmarks/DATASET.md): 36-task, 12-country evaluation suite and parity checks.
- [`assets/brand/README.md`](assets/brand/README.md): brand mark, warm palette, and SVG/PNG assets.
- [`scripts/build_skill_zip.py`](scripts/build_skill_zip.py): builds self-contained `dist/costanatomy-skill.zip`.
- [`CHANGELOG.md`](CHANGELOG.md): release notes.

</details>

## License

CostAnatomy is source-available (not OSI Open Source); every formula and script is public to inspect.

| Usage | License | Cost |
| :--- | :--- | :--- |
| Personal study, students, public research, schools, charitable non-profits, government | [PolyForm Noncommercial 1.0.0](LICENSE) | Free |
| Work, freelancers and sole proprietors billing clients, companies, commercial AI workflows | [Commercial License](COMMERCIAL-LICENSE.md) | Paid |

See [NOTICE](NOTICE), [TRADEMARKS.md](TRADEMARKS.md), [CLA.md](CLA.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md). Built by Kareem Safwat ([kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)).
