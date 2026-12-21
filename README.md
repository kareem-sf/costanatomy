<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/costanatomy-lockup-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/costanatomy-lockup.svg">
    <img alt="CostAnatomy" src="assets/costanatomy-lockup.svg" width="260">
  </picture>
</p>

<p align="center">
  <strong>Dissect every construction rate down to its raw origin.</strong><br>
  Prompt-first, zero-dependency, first-principles Direct Cost &amp; supply-chain engine.<br>
  <a href="README.ar.md">النسخة العربية (Arabic README)</a>
</p>

## Why CostAnatomy?

Traditional estimating tools treat supplier and subcontractor quotes as black boxes. **CostAnatomy** dissects any single construction item — anywhere in the world — from its **raw commodities** through **manufacturing, forming, surface treatment, logistics, customs, intermediaries, and site execution** to deliver your **Direct Cost** (ready to plug straight into your BOQ, including every upstream actor's margin below you while strictly excluding your own OH&amp;P).

- **100% Prompt-First:** Works directly inside ChatGPT, Claude, Gemini, or any AI agent harness.
- **Direct Cost to Asker (Cost, Not Selling Price):** Captures every upstream factory, distributor, and subcontractor margin you actually pay, while stopping right before your own OH&amp;P and keeping recoverable VAT isolated outside Direct Cost.
- **Zero Hardcoding:** No stale country tax/duty presets. The AI researches live market prices, FX, customs, VAT, and wages dynamically for any country.
- **Smart Adaptive + Mandatory Approval Gate:** The agent proposes its depth level, stages, and variables — and waits for your explicit **Approve** before running.
- **Zero External Dependencies (Fresh-OS Ready):** `100% Pure Python 3 Standard Library` (`dependencies = []`). Generates formula-driven **Basic B&W Excel (`.xlsx`)** and **Offline Interactive B&W HTML (`.html`)** on any fresh Windows, macOS, or Linux machine — not even `openpyxl` is required.
- **Hard Math Lock:** The LLM never does arithmetic mentally. Every calculation runs deterministically in Python using `decimal.Decimal` (compounding waste, Margin vs. Markup, recoverable VAT isolation, Tornado sensitivity, and AACE 56R-08 confidence bands).

## Quick Start (Prompt-First — Zero Installation)

Copy and paste this prompt into ChatGPT, Claude, or Gemini:

> Read `https://github.com/kareem-sf/costanatomy` (`llms.txt` and `SKILL.md`) and use **CostAnatomy** to dissect this item from raw materials to my Direct Cost:
> **[Describe your item, your role (e.g. Main Contractor), location, quantity, and optional single quoted price]**
> Show me your proposed plan and wait for my approval before running.

## Run Locally on Any Fresh OS (Python 3.10+, Zero `pip install`)

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

# Run the included Curtain Wall (Egypt) example
python3 -m costanatomy analyze examples/sah_5209_single_8m_egypt.json \
  --xlsx out/curtain_wall.xlsx \
  --html out/curtain_wall.html \
  --chat

# Run unit tests
python3 -m unittest discover -s tests -v
```

## License — Source-Available (Not OSI Open Source)

The source code and skill instructions are public so you can inspect and audit every formula.

| User Type | License | Cost |
| :--- | :--- | :--- |
| **Individuals, Students, Research, Non-Profits, Government** | [PolyForm Noncommercial 1.0.0](LICENSE) | **Free** |
| **Companies, Contracting/Consulting Firms, Paid Commercial Work** | [Commercial License](COMMERCIAL-LICENSE.md) | **Paid** |

Contributors must agree to [CLA.md](CLA.md).

## Author

Built by **Kareem Safwat** — [kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)
