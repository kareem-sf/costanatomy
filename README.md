<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="360">
  </picture>
</p>

# CostAnatomy

`v0.0.1` · [Live Demo & Download](https://kareemsafwat.com/costanatomy) · English | [العربية](README.ar.md)

Give your AI assistant one construction BOQ item, a city, a quantity, and your role. CostAnatomy performs a live Market Price Survey and 6-pillar first-principles Rate Build-Up (materials + freight/handling, trade fixings, execution plant/curing/QC, burdened crew wages + housing/transport/meals/PPE, off-hours overtime/supervision, and statutory levies/margin) to Net Direct Cost, plus Economies-of-Scale Quantity Breakpoints (25% / 100% / 250%) and optional execution-method sensitivity. Results export as a 3-sheet QS Rate Build-Up Excel workbook (live formulas with cached values and financial color coding), a minimalist warm interactive web report (System/Light/Dark modes, 3 Site-Type Presets, and automatic Arabic RTL / English LTR), and Bidi-proof step-by-step equations in chat. The assistant proposes a clean engineering plan and waits for your `Approve`, then runs a zero-dependency Python 3.10+ engine (`decimal.Decimal`) so the model never performs arithmetic in text.

Ask your assistant:
> Dissect 1,500 m2 of turnkey thermal-break stick curtain wall (55 mm 6063-T6 PVDF aluminum + 6+12+6 mm Low-E Argon tempered DGU) in New Cairo for me as a Main Contractor.

CostAnatomy builds a 6-stage, 6-pillar turnkey graph from primary aluminum billet and raw float glass to site glazing and computes **13,889.44 EGP/m2** Net Direct Cost to Main Contractor (20,834,160.00 EGP total; 1,488.15 EGP/m2 upstream facade-subcontractor margin; 1,944.52 EGP/m2 recoverable 14% VAT isolated separately for 15,833.96 EGP/m2 gross cash outlay), reconciled inside the 11,500 to 16,500 EGP/m2 local market envelope.

Explore both live interactive reports at [kareemsafwat.com/costanatomy](https://kareemsafwat.com/costanatomy): New Cairo stick curtain wall (**13,889.44 EGP/m2**) and New Administrative Capital 10 cm plain concrete blinding (**407.87 EGP/m2** / **4,078.70 EGP/m3**, 57.10 EGP/m2 recoverable VAT isolated, 464.97 EGP/m2 gross, 350 to 490 EGP/m2 market envelope), plus the verified `v0.0.1` offline skill archive and SHA256 checksum.

<p align="center"><img src="assets/report_preview.png" alt="CostAnatomy interactive HTML report preview showing 13,889.44 EGP/m2 Net Direct Cost for a turnkey thermal-break stick curtain wall in New Cairo" width="860"></p>

## What it does not do

- Models one BOQ item per run, not full multi-trade tender summaries.
- Stops at your Direct Cost. It excludes your own company overhead and profit and keeps recoverable VAT separate.
- Ships no built-in price book or tax table. The assistant surveys the latest live local prices (recording market ranges and pricing at the arithmetic mean), tax rules, and exchange rates globally on the web (checking [QS Mind](https://qsmind.app) dynamically first for covered markets such as Egypt, Saudi Arabia, and the UAE before open web survey).

## Setup

### ChatGPT, Claude, or Gemini (web and desktop)

Consumer chat apps run Python in an offline sandbox. Download [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) (zero external dependencies, keep it zipped) and upload it once (or attach it as a Project file if your account has no Skills tab yet):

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

python3 -m costanatomy analyze examples/plain_concrete_nac_egypt.json \
  --xlsx out/plain_concrete_nac.xlsx --html out/plain_concrete_nac.html --chat
python3 -m costanatomy analyze examples/curtain_wall_egypt.json \
  --xlsx out/curtain_wall.xlsx --html out/curtain_wall.html --chat
python3 -m costanatomy qsmind prices --country egypt --query "rebar" --limit 15
python3 -m costanatomy fx --base USD --target EGP
python3 -m unittest
```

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
