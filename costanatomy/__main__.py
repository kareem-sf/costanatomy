"""CLI entry point for CostAnatomy v0.0.1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .connectors import fetch_fx_rates
from .engine import ValidationError, load_and_analyze
from .export_chat import render_chat_markdown
from .export_html import export_to_html
from .export_xlsx import export_to_xlsx


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="costanatomy",
        description="CostAnatomy — Zero-dependency construction cost-cycle dissection engine.",
    )
    parser.add_argument("--version", action="version", version=f"costanatomy {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_an = sub.add_parser("analyze", help="Validate and deterministically analyze a Cost Graph JSON file.")
    p_an.add_argument("input_json", help="Path to Cost Graph JSON file.")
    p_an.add_argument("--xlsx", help="Optional output path for Basic B&W formula-driven .xlsx workbook.")
    p_an.add_argument("--html", help="Optional output path for Basic B&W interactive offline .html report.")
    p_an.add_argument("--json-out", help="Optional output path for computed result JSON.")
    p_an.add_argument("--chat", action="store_true", help="Print Markdown summary to stdout for Chat-Only mode.")
    p_an.add_argument("--no-sensitivity", action="store_true", help="Skip ±10%/+20% sensitivity pass.")

    p_fx = sub.add_parser("fx", help="Optional helper: fetch live reference FX rates (requires internet).")
    p_fx.add_argument("--base", default="USD", help="Base currency code (default: USD).")
    p_fx.add_argument("--target", help="Optional single target currency code to print.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "fx":
        res = fetch_fx_rates(args.base)
        if args.target and res.get("status") == "ok":
            tgt = args.target.upper()
            out = {
                "status": "ok",
                "base": res["base"],
                "target": tgt,
                "rate": res["rates"].get(tgt),
                "as_of": res["as_of"],
                "source_url": res["source_url"],
            }
            print(json.dumps(out, indent=2))
        else:
            print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ok" else 1

    if args.command == "analyze":
        try:
            result = load_and_analyze(args.input_json, include_sensitivity=not args.no_sensitivity)
        except (ValidationError, FileNotFoundError, json.JSONDecodeError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        if args.json_out:
            out_p = Path(args.json_out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

        if args.xlsx:
            export_to_xlsx(result, args.xlsx)

        if args.html:
            export_to_html(result, args.html)

        if args.chat or (not args.xlsx and not args.html and not args.json_out):
            print(render_chat_markdown(result))

        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
