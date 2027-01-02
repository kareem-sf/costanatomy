"""CLI entry point for CostAnatomy."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import __version__
from .connectors import (
    VALID_QSMIND_PRICING_BASES,
    fetch_fx_rates,
    fetch_qsmind_dir,
    fetch_qsmind_fx_rate,
    fetch_qsmind_history,
    fetch_qsmind_prices,
    fetch_qsmind_summary,
    fetch_qsmind_trial,
)
from .engine import ValidationError, load_and_analyze
from .export_chat import render_chat_markdown
from .export_html import export_to_html
from .export_xlsx import export_to_xlsx


_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_LANG_RE = re.compile(r"^[a-z]{2}$")


def _atomic_write_text(dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".ca_out_", suffix=".tmp", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, dest)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            tmp_path = Path(tmp_name)
        raise


def _ensure_utf8_stdio() -> None:
    """Ensure stdout/stderr never crash with UnicodeEncodeError on Windows cp1252 or ASCII pipes."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                enc = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
                if enc and enc != "utf8":
                    reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                continue


def _emit_connector_result(res: dict[str, Any]) -> int:
    status = res.get("status")
    if status == "ok":
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print(json.dumps(res, indent=2, ensure_ascii=False), file=sys.stderr)
    return 2 if status == "error" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="costanatomy",
        description="CostAnatomy - Zero-dependency construction Rate Build-Up and Direct Cost dissection engine.",
    )
    parser.add_argument("--version", action="version", version=f"costanatomy {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_an = sub.add_parser("analyze", help="Validate and deterministically analyze a Cost Graph JSON file.")
    p_an.add_argument("input_json", help="Path to Cost Graph JSON file.")
    p_an.add_argument("--xlsx", help="Optional output path for formula-driven QS Rate Build-Up .xlsx workbook.")
    p_an.add_argument("--html", help="Optional output path for minimalist warm interactive .html report.")
    p_an.add_argument(
        "--font-dir",
        help="Optional local directory of Thmanyah .woff2 font files to inline into standalone HTML reports.",
    )
    p_an.add_argument("--json-out", help="Optional output path for computed result JSON.")
    p_an.add_argument("--chat", action="store_true", help="Print step-by-step Rate Build-Up summary to stdout.")
    p_an.add_argument("--no-sensitivity", action="store_true", help="Skip +/-10%%/+20%% sensitivity pass.")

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
    p_fx.add_argument(
        "--lang",
        default="en",
        help="2-letter language code for QS Mind citation URLs when matched (default: en).",
    )
    p_fx.add_argument(
        "--no-qsmind",
        action="store_true",
        help="Skip QS Mind central-bank FX discovery and query open.er-api.com directly.",
    )
    p_fx.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass the 15-minute local disk cache when querying QS Mind FX.",
    )

    p_qs = sub.add_parser(
        "qsmind",
        help="Optional helper: query QS Mind (qsmind.app) public market prices, history, and supplier directory.",
    )
    qs_sub = p_qs.add_subparsers(dest="qsmind_command", required=True)

    p_qs_sum = qs_sub.add_parser("summary", help="List markets, categories, and central-bank FX published on QS Mind.")
    p_qs_sum.add_argument("--lang", default="en", help="2-letter language code (default: en).")
    p_qs_sum.add_argument("--no-cache", action="store_true", help="Bypass the 15-minute local disk cache.")

    p_qs_pr = qs_sub.add_parser("prices", help="Search bounded QS Mind market prices (/data/prices/search.json).")
    p_qs_pr.add_argument(
        "--country",
        required=True,
        help="Country slug or alias (e.g. egypt/eg, saudi/sa/ksa, uae/ae, or any market in summary).",
    )
    p_qs_pr.add_argument(
        "--query",
        required=True,
        help="Required bilingual search query (English or Arabic, 1-200 chars).",
    )
    p_qs_pr.add_argument(
        "--pricing-basis",
        "--basis",
        dest="pricing_basis",
        help=(
            "Optional pricing basis filter: "
            + ", ".join(VALID_QSMIND_PRICING_BASES)
            + " (prefer over legacy --type so equipment_purchase, supply_and_install, and site_works are preserved)."
        ),
    )
    p_qs_pr.add_argument(
        "--type",
        "--item-type",
        dest="item_type",
        help="Optional legacy item type filter: material, labour (or labor), or equipment.",
    )
    p_qs_pr.add_argument("--category", help="Optional QS Mind category slug filter (e.g. steel-rebar, cement-gypsum).")
    p_qs_pr.add_argument("--lang", default="en", help="2-letter language code (default: en).")
    p_qs_pr.add_argument("--limit", type=int, default=15, help="Max items to return (1..15; default: 15).")
    p_qs_pr.add_argument("--no-cache", action="store_true", help="Bypass the 15-minute local disk cache.")

    p_qs_tr = qs_sub.add_parser(
        "trial",
        help="Fetch QS Mind 25-item tri-market evaluation sample (/api/v1/prices/trial; requires qsm_trl_* or qsm_live_* key).",
    )
    p_qs_tr.add_argument("--country", help="Optional country slug or alias filter (egypt/eg, saudi/sa/ksa, uae/ae).")
    p_qs_tr.add_argument("--query", help="Optional bilingual search filter over the 25-item trial sample.")
    p_qs_tr.add_argument(
        "--pricing-basis",
        "--basis",
        dest="pricing_basis",
        help="Optional pricing basis filter: " + ", ".join(VALID_QSMIND_PRICING_BASES) + ".",
    )
    p_qs_tr.add_argument("--type", "--item-type", dest="item_type", help="Optional legacy item type filter.")
    p_qs_tr.add_argument("--category", help="Optional category slug filter.")
    p_qs_tr.add_argument("--lang", default="en", help="2-letter language code (default: en).")
    p_qs_tr.add_argument("--limit", type=int, default=25, help="Max items to return (1..25; default: 25).")
    p_qs_tr.add_argument("--no-cache", action="store_true", help="Bypass the 15-minute local disk cache.")

    p_qs_hist = qs_sub.add_parser("history", help="Fetch price history for a QS Mind item UUID.")
    p_qs_hist.add_argument("--id", required=True, dest="item_id", help="QS Mind item UUID.")
    p_qs_hist.add_argument("--lang", default="en", help="2-letter language code (default: en).")
    p_qs_hist.add_argument("--no-cache", action="store_true", help="Bypass the 15-minute local disk cache.")

    p_qs_dir = qs_sub.add_parser("dir", help="Search QS Mind directory of contractors, subcontractors, and suppliers.")
    p_qs_dir.add_argument("--query", required=True, help="Search query (trade, material, or company name).")
    p_qs_dir.add_argument("--country", help="Optional country slug or ISO-2 alias filter.")
    p_qs_dir.add_argument("--lang", default="en", help="2-letter language code (default: en).")
    p_qs_dir.add_argument("--limit", type=int, default=10, help="Max hits to return (1..30; default: 10).")
    p_qs_dir.add_argument("--no-cache", action="store_true", help="Bypass the 15-minute local disk cache.")

    return parser


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "qsmind":
        use_cache = not getattr(args, "no_cache", False)
        if args.qsmind_command == "summary":
            return _emit_connector_result(fetch_qsmind_summary(lang=args.lang, use_cache=use_cache))
        if args.qsmind_command == "prices":
            kw: dict[str, Any] = {
                "country": args.country,
                "query": args.query,
                "lang": args.lang,
                "limit": args.limit,
                "item_type": args.item_type,
                "category": args.category,
                "use_cache": use_cache,
            }
            if getattr(args, "pricing_basis", None) is not None:
                kw["pricing_basis"] = args.pricing_basis
            return _emit_connector_result(fetch_qsmind_prices(**kw))
        if args.qsmind_command == "trial":
            return _emit_connector_result(
                fetch_qsmind_trial(
                    lang=args.lang,
                    country=args.country,
                    query=args.query,
                    pricing_basis=args.pricing_basis,
                    item_type=args.item_type,
                    category=args.category,
                    limit=args.limit,
                    use_cache=use_cache,
                )
            )
        if args.qsmind_command == "history":
            return _emit_connector_result(
                fetch_qsmind_history(item_id=args.item_id, lang=args.lang, use_cache=use_cache)
            )
        if args.qsmind_command == "dir":
            return _emit_connector_result(
                fetch_qsmind_dir(
                    query=args.query,
                    country=args.country,
                    lang=args.lang,
                    limit=args.limit,
                    use_cache=use_cache,
                )
            )
        return 1

    if args.command == "fx":
        base_norm = args.base.strip().upper()
        if not _CURRENCY_RE.fullmatch(base_norm):
            err_out = {
                "status": "error",
                "base": base_norm,
                "error": f"Invalid base ISO-4217 currency code: {args.base!r}.",
            }
            print(json.dumps(err_out, indent=2, ensure_ascii=False), file=sys.stderr)
            return 2
        lang_norm = args.lang.strip().lower()
        if not _LANG_RE.fullmatch(lang_norm):
            err_out = {
                "status": "error",
                "lang": args.lang,
                "error": f"Invalid 2-letter language code: {args.lang!r}.",
            }
            print(json.dumps(err_out, indent=2, ensure_ascii=False), file=sys.stderr)
            return 2
        if args.target is not None:
            tgt = args.target.strip().upper()
            if not _CURRENCY_RE.fullmatch(tgt):
                err_out = {
                    "status": "error",
                    "base": base_norm,
                    "target": tgt,
                    "error": f"Unknown or invalid target ISO-4217 currency code: {args.target!r}.",
                }
                print(json.dumps(err_out, indent=2, ensure_ascii=False), file=sys.stderr)
                return 2
            if base_norm == "USD" and not args.no_qsmind:
                qs_fx = fetch_qsmind_fx_rate(
                    tgt,
                    lang=lang_norm,
                    use_cache=not getattr(args, "no_cache", False),
                )
                if qs_fx.get("status") == "ok":
                    print(json.dumps(qs_fx, indent=2, ensure_ascii=False))
                    return 0

        res = fetch_fx_rates(base_norm)
        if res.get("status") != "ok":
            print(json.dumps(res, indent=2, ensure_ascii=False), file=sys.stderr)
            return 2 if res.get("status") == "error" else 1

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
        for flag_name, flag_val in (
            ("--xlsx", args.xlsx),
            ("--html", args.html),
            ("--json-out", args.json_out),
            ("--font-dir", getattr(args, "font_dir", None)),
        ):
            if flag_val is not None and not str(flag_val).strip():
                print(f"ERROR: {flag_name} output path cannot be empty.", file=sys.stderr)
                return 2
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
            RecursionError,
            OSError,
            ValueError,
        ) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        try:
            if args.json_out:
                out_p = Path(args.json_out)
                _atomic_write_text(out_p, json.dumps(result, indent=2, ensure_ascii=False) + "\n")

            if args.xlsx:
                export_to_xlsx(result, args.xlsx)

            if args.html:
                export_to_html(result, args.html, font_dir=getattr(args, "font_dir", None))
        except (ValidationError, FileNotFoundError, IsADirectoryError, PermissionError, OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        if args.chat or (not args.xlsx and not args.html and not args.json_out):
            try:
                print(render_chat_markdown(result))
            except BrokenPipeError:
                return 0
            except (ValidationError, ValueError, OSError) as exc:
                print(f"ERROR: {exc}", file=sys.stderr)
                return 2

        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
