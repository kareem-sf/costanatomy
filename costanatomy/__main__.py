"""CLI entry point for CostAnatomy."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import __version__
from .connectors import fetch_fx_rates
from .engine import ValidationError, load_and_analyze
from .export_chat import render_chat_markdown
from .export_html import export_to_html
from .export_xlsx import export_to_xlsx


_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _ensure_utf8_stdio() -> None:
    """Ensure stdout/stderr never crash with UnicodeEncodeError on Windows cp1252 or ASCII pipes."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                enc = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
                if enc and enc != "utf8":
                    reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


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
    p_fx.add_argument(
        "--base",
        default="USD",
        help="Foreign/source ISO-4217 currency code (1 BASE = rate TARGET; default: USD).",
    )
    p_fx.add_argument(
        "--target",
        help="Optional target/project ISO-4217 currency code to print (e.g. EGP for fx_rates.USD).",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "fx":
        res = fetch_fx_rates(args.base)
        if res.get("status") != "ok":
            print(json.dumps(res, indent=2, ensure_ascii=False), file=sys.stderr)
            return 1

        rates = res.get("rates")
        if not isinstance(rates, dict):
            err_out = {"status": "error", "error": "FX response missing valid 'rates' mapping."}
            print(json.dumps(err_out, indent=2, ensure_ascii=False), file=sys.stderr)
            return 1

        if args.target is not None:
            tgt = args.target.strip().upper()
            if not _CURRENCY_RE.fullmatch(tgt) or tgt not in rates:
                err_out = {
                    "status": "error",
                    "base": res.get("base", ""),
                    "target": tgt,
                    "error": f"Unknown or invalid target ISO-4217 currency code: {args.target!r}.",
                }
                print(json.dumps(err_out, indent=2, ensure_ascii=False), file=sys.stderr)
                return 2
            rate_val = rates[tgt]
            out = {
                "status": "ok",
                "base": res["base"],
                "target": tgt,
                "rate": rate_val,
                "as_of": res["as_of"],
                "source_url": res["source_url"],
                "fx_rates_entry": {
                    res["base"]: {
                        "rate": rate_val,
                        "as_of": res["as_of"],
                        "source_url": res["source_url"],
                    }
                },
            }
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return 0

        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "analyze":
        try:
            in_path = Path(args.input_json)
            if in_path.is_dir():
                print(
                    f"ERROR: Input path is a directory, expected a JSON file: {args.input_json}",
                    file=sys.stderr,
                )
                return 2
            result = load_and_analyze(in_path, include_sensitivity=not args.no_sensitivity)
        except (
            ValidationError,
            FileNotFoundError,
            IsADirectoryError,
            PermissionError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            OSError,
        ) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        try:
            if args.json_out:
                out_p = Path(args.json_out)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

            if args.xlsx:
                export_to_xlsx(result, args.xlsx)

            if args.html:
                export_to_html(result, args.html)
        except (ValidationError, IsADirectoryError, PermissionError, OSError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        if args.chat or (not args.xlsx and not args.html and not args.json_out):
            print(render_chat_markdown(result))

        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
