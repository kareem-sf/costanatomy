<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="360">
  </picture>
</p>

# CostAnatomy

`v0.0.1` · English | [العربية](README.ar.md)

Give your AI assistant one construction BOQ item, a city, a quantity, and your role. CostAnatomy produces a Direct Cost breakdown from raw materials to site installation, exported as a classic black-and-white formula-driven `.xlsx` workbook, an offline interactive `.html` report, and a Markdown summary. The assistant proposes a plan and waits for your `Approve`, then runs a zero-dependency Python 3.10+ engine (`decimal.Decimal`) so the model never performs waterfall arithmetic in text.

Ask your assistant:
> Dissect 1,500 m2 of thermal-break stick curtain wall (6063-T6 aluminum + 6+12+6 mm Low-E Argon DGU) in New Cairo for me as a Main Contractor. Check a supplier quote of 24,500 EGP/m2.

CostAnatomy builds a 7-stage graph from primary aluminum billet to site hoisting and computes **18,280.83 EGP/m2** Direct Cost (2,245.01 EGP/m2 upstream margin, 2,559.32 EGP/m2 recoverable VAT kept separate). That puts the 24,500 EGP/m2 quote **+34.0%** above Direct Cost, against a 16,200 to 19,800 EGP/m2 local market envelope.

<p align="center"><img src="assets/report_preview.png" alt="CostAnatomy interactive HTML report preview for a thermal-break stick curtain wall in New Cairo" width="860"></p>

## What it does not do

- Models one BOQ item per run, not full multi-trade tender summaries.
- Stops at your Direct Cost. It excludes your own company overhead and profit and keeps recoverable VAT separate.
- Ships no built-in price book or tax table. The assistant looks up current local prices, tax rules, and exchange rates on the web.

## Setup

### ChatGPT, Claude, or Gemini (web and desktop)

Consumer chat apps run Python in an offline sandbox. Download [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) (~68 KB, zero external dependencies, keep it zipped) and upload it once (or attach it as a Project file if your account has no Skills tab yet):

- Claude (all plans, including Free): Settings -> Capabilities -> Code execution, then Customize -> Skills -> + -> Upload a skill.
- ChatGPT (Plus, Pro, Team, or Enterprise): Sidebar -> Plugins -> Skills -> Add -> Upload from your computer.
- Gemini (Web or Enterprise): Skills -> + -> Upload skill.

Then ask in plain language:
> Dissect this BOQ item from raw materials to my Direct Cost as a Main Contractor: [item, spec, city/country, quantity, optional quote]. Show your plan and wait for my Approve before running.

### Cursor, Antigravity, Claude Code, Codex, or Gemini CLI

Local coding agents can install and run the CLI directly. Paste one prompt (or install directly with `python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip`):

> Read `https://github.com/kareem-sf/costanatomy` (`llms.txt` and `SKILL.md`), install or run CostAnatomy, and dissect this BOQ item to my Direct Cost: [item, role, location, quantity, optional quote]. Show your plan and wait for my Approve before running.

## Run locally

Requires Python 3.10+ with zero third-party packages:

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

python3 -m costanatomy analyze examples/curtain_wall_egypt.json \
  --xlsx out/curtain_wall.xlsx --html out/curtain_wall.html --chat
python3 -m costanatomy fx --base USD --target EGP
python3 -m unittest
```

<details>
<summary>Reference and maintainer links</summary>

- [`llms.txt`](llms.txt): machine-readable repository index.
- [`SKILL.md`](SKILL.md): skill workflow and canonical Cost Graph schema (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md)).
- [`benchmarks/DATASET.md`](benchmarks/DATASET.md): 36-task, 12-country evaluation suite and parity checks.
- [`assets/brand/README.md`](assets/brand/README.md): brand mark, warm palette, and SVG/PNG assets.
- [`scripts/build_skill_zip.py`](scripts/build_skill_zip.py): builds `dist/costanatomy-skill.zip` (~68 KB).
- [`CHANGELOG.md`](CHANGELOG.md): release notes.

</details>

## License

CostAnatomy is source-available (not OSI Open Source); every formula and script is public to inspect.

| Usage | License | Cost |
| :--- | :--- | :--- |
| Personal study, students, public research, schools, charitable non-profits, government | [PolyForm Noncommercial 1.0.0](LICENSE) | Free |
| Work, freelancers and sole proprietors billing clients, companies, commercial AI workflows | [Commercial License](COMMERCIAL-LICENSE.md) | Paid |

See [NOTICE](NOTICE), [TRADEMARKS.md](TRADEMARKS.md), [CLA.md](CLA.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md). Built by Kareem Safwat ([kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)).
