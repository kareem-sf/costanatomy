<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="380">
  </picture>
</p>

<h1 align="center">CostAnatomy (<code>v0.0.1</code>)</h1>

<p align="center">
  <strong>Dissect every construction rate down to its raw origin.</strong><br>
  Prompt-first, zero-dependency, first-principles Direct Cost &amp; supply-chain dissection engine.<br>
  <strong>English</strong> | <a href="README.ar.md"><strong>العربية (Arabic README)</strong></a>
</p>

---

## Why CostAnatomy?

Traditional estimating tools treat supplier and subcontractor quotes as black boxes. **CostAnatomy** dissects any single construction BOQ item — anywhere in the world — from its **raw commodities** through **manufacturing, forming, surface treatment, logistics, customs, intermediaries, and site execution** to deliver your **Direct Cost** (ready to enter directly into your BOQ, including every upstream actor's margin below you while strictly excluding your own OH&amp;P).

- **100% Prompt-First:** Works directly inside ChatGPT, Claude, Gemini, Cursor, Antigravity, Claude Code, Codex, or Gemini CLI.
- **Direct Cost to Asker (Cost, Not Selling Price):** Captures every upstream factory, distributor, and specialist subcontractor margin not already embedded in published price lists, while stopping strictly before your own OH&amp;P and keeping recoverable VAT isolated outside Direct Cost.
- **Zero Hardcoding (Live Web Research):** No stale country tax, customs, or trade price presets. The AI researches current market prices (`<=45`-day freshness), FX rates, statutory tax regimes, customs duties, and crew wages dynamically for your exact project city and date.
- **Smart Adaptive + Mandatory Approval Gate:** The agent proposes its analysis plan (`asker_role`, depth level `L1`/`L2`/`L3`, stages, live variables, output format) and waits for your explicit **Approve** before executing.
- **Zero External Dependencies (Fresh-OS &amp; Air-Gapped Ready):** `100% Pure Python 3 Standard Library` (`dependencies = []`). Generates formula-driven **Basic Black &amp; White Excel (`.xlsx`)**, **Offline Interactive Black &amp; White HTML (`.html`)**, and **Chat Markdown** on any fresh Windows, macOS, or Linux machine — not even `openpyxl` is required.
- **Hard Math Lock &amp; Cold-Eye Self-Audit:** The LLM never performs waterfall arithmetic mentally. Every calculation runs deterministically in Python using `decimal.Decimal` (compounding waste, Margin vs. Markup, embedded &amp; output VAT symmetry, Tornado sensitivity, AACE RP 56R-08 confidence bands, AACE RP 110R-20 Dual-Oracle market triangulation, and 20+ Cold-Eye engineering checks).

---

## Quick Start — Choose Your AI Assistant

### Option 1: ChatGPT, Claude, or Gemini (Web &amp; Desktop Apps)

Consumer chat apps run Python inside an offline sandbox (their code container cannot download Python packages from GitHub via chat URLs). Upload our self-contained **`costanatomy-skill.zip`** (~56 KB, zero external dependencies) **once**:

1. **Download [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip)** (keep it zipped).
2. **Upload it once** in your AI app:
   - **Claude (Web / Desktop — all plans including Free):** Enable **Settings → Capabilities → Code execution** → **Customize → Skills → + → Upload a skill** → select `costanatomy-skill.zip`.
   - **ChatGPT (Web / Desktop — Plus, Pro, Team, or Enterprise recommended):** Sidebar → **Plugins → Skills → Add → Upload from your computer** → select `costanatomy-skill.zip`.
   - **Gemini (Web / Enterprise):** **Skills → + → Upload skill** → select `costanatomy-skill.zip`.
   - *(Tip: If your account does not show a Skills tab yet, attach `costanatomy-skill.zip` once as a Project File inside a ChatGPT or Claude Project.)*
3. **Dissect any BOQ item in plain language:**
   > Dissect this BOQ item from raw materials to my Direct Cost as a Main Contractor: **[describe item, specification, city/country, quantity, and optional single quoted price]**. Show me your proposed plan and wait for my approval before running.

### Option 2: Cursor, Antigravity, Claude Code, Codex, or Gemini CLI (One Prompt Only)

Local AI coding &amp; engineering agents have direct tool execution (no manual download, `git`, or PyPI required). Paste:

> Read `https://github.com/kareem-sf/costanatomy` (`llms.txt` and `SKILL.md`), install or run **CostAnatomy**, and dissect this BOQ item from raw materials to my Direct Cost:
> **[Describe your item, your role (e.g. Main Contractor), location, quantity, and optional single quoted price]**
> Show me your proposed plan and wait for my approval before running.

---

## Run Locally on Any Fresh OS (Python 3.10+, Zero `pip install` Dependencies)

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

# Run an included Cost Graph example across Excel, HTML, JSON & Chat
python3 -m costanatomy analyze examples/sah_5209_single_8m_egypt.json \
  --xlsx out/curtain_wall.xlsx \
  --html out/curtain_wall.html \
  --json-out out/curtain_wall_result.json \
  --chat

# Optional: fetch live reference FX rate (online terminal helper)
python3 -m costanatomy fx --base USD --target EGP

# Build offline Agent Skill archive & run the zero-dependency test suite
python3 scripts/build_skill_zip.py
python3 -m unittest -v
```

<details>
<summary>For AI Assistants &amp; Maintainers</summary>

- **Machine-readable index:** [`llms.txt`](llms.txt)
- **Skill instructions &amp; canonical Cost Graph schema:** [`SKILL.md`](SKILL.md) (mirrored at [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md))
- **Direct Python install (no `git`, no PyPI):** `python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip`
- **Build offline skill archive locally:** `python3 scripts/build_skill_zip.py` (outputs `dist/costanatomy-skill.zip`)
- **Multi-market evaluation suite:** [`benchmarks/DATASET.md`](benchmarks/DATASET.md) — 36-task, 12-country deterministic &amp; live cost-engineering evaluation suite (`0.00`-penny Python/Excel/HTML execution parity, volatility perturbation checks, and adversarial trap tests)
- **Brand identity &amp; logo assets:** [`assets/brand/README.md`](assets/brand/README.md)
- **Release history:** [`CHANGELOG.md`](CHANGELOG.md)

</details>

---

## License — Source-Available (Not OSI Open Source)

The source code and skill instructions are public so you can inspect and audit every formula.

| Usage Type | License | Cost |
| :--- | :--- | :--- |
| **Personal, Students &amp; Permitted Noncommercial Organizations** (personal study, students, public research, educational institutions, charitable non-profits, government) | [PolyForm Noncommercial 1.0.0](LICENSE) | **Free** |
| **Work, Freelancers, Companies &amp; Any Commercial Use** (freelancers / sole proprietors billing clients, contracting &amp; consulting firms, internal business teams, commercial AI workflows) | [Commercial License](COMMERCIAL-LICENSE.md) | **Paid** |

See [NOTICE](NOTICE), [TRADEMARKS.md](TRADEMARKS.md), [CLA.md](CLA.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md).

## Author

Built by **Kareem Safwat** — [kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)
