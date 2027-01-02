"""Self-contained interactive HTML5 report exporter for CostAnatomy (Stitch v7 & Approved #02 Identity).

Zero external dependencies (100% Python 3 Standard Library, zero CDN or network requests).
Features:
  - Approved #02 Folded C-A Monogram inline SVG mark (CSS-variable dark/light reactive) + data-URI favicon
  - Warm Charcoal (#11100E / #181614 / #151311) dark-first editorial palette + Warm Paper (#FAF8F5) light mode
    + Burnt Copper (#D97757 dark / #C45C3A light) accents + Self-Perform Emerald (#22C55E / #10B981)
  - Morphing floating glass topbar with frameless borderless utility icon buttons (AR/EN, Dark/Light, Reset)
    and primary copper Print PDF pill button
  - Editorial horizon header, live editable BOQ quantity, technical spec stripe, open hairline 4-KPI strip
  - Top-lit specular dissection stage: 2D Architectural Cross-Section + Concentric Cost Ring + 3D Shaded
    Isometric Cutaway with live Peel Subcon Margin toggle, Active Pillar Inspector, and 6-pillar hairline strip
  - Open hairline 2-column decision panel: Execution Method Comparison (editable payroll insurance %) and
    Economies of Scale Breakpoints (25% / 100% / 250%)
  - Interactive First-Principles Rate Ledger with sliding-pill Site Burden & Market Range controls and
    collapsible hairline accordions for all 6 CostAnatomy buildup types
  - Exact 24-decimal BigInt fixed-point JS engine with 0.00-penny parity to Python Decimal and OOXML Excel
  - Bilingual EN / AR RTL with Bidi-proof equation isolation and spotless light-paper @media print PDF layout
"""

from __future__ import annotations

import base64
import html
import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ._attribution import (
    AUTHOR_NAME,
    AUTHOR_NAME_AR,
    COPYRIGHT_NOTICE,
    COPYRIGHT_YEAR,
    EDITION_AR,
    EDITION_EN,
    TOOL_LABEL,
    TOOL_VERSION,
    WEBSITE_HOST,
    WEBSITE_URL,
)
from ._buildup import AR_CURRENCY_LABELS, CURRENCY_DECIMALS, PILLAR_DEFS, _UNIT_MAP_AR, _UNIT_MAP_EN
from .engine import AACE_BANDS


def _safe_embed_json(obj: Any) -> str:
    return (
        json.dumps(obj, ensure_ascii=False, allow_nan=False)
        .replace("\u2014", "-")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


_PILLAR_DEFS_JS = _safe_embed_json(
    {
        str(pid): {"ar": pinfo["title_ar"], "en": pinfo["title_en"]}
        for pid, pinfo in PILLAR_DEFS.items()
    }
)
_AACE_BANDS_JS = _safe_embed_json(
    {
        cls_name: {
            "label": info["label"],
            "lowPct": int(info["low_pct"] * 100),
            "highPct": int(info["high_pct"] * 100),
        }
        for cls_name, info in AACE_BANDS.items()
    }
)
_AR_CURRENCIES_JS = _safe_embed_json(AR_CURRENCY_LABELS)
_CURRENCY_DECIMALS_JS = _safe_embed_json(CURRENCY_DECIMALS)
_UNIT_MAP_AR_JS = _safe_embed_json(_UNIT_MAP_AR)
_UNIT_MAP_EN_JS = _safe_embed_json(_UNIT_MAP_EN)

# Approved #02 Folded C-A Monogram vector paths (identical across customizable dark/light marks)
_MARK_PATH_A = (
    "M102.71 75.43 C101.42 74.39 100.54 72.93 99.36 71.76 "
    "C97.19 69.60 94.52 67.69 91.80 66.30 C90.11 65.44 88.32 64.87 86.52 64.32 "
    "C85.75 64.08 84.71 64.35 84.14 63.71 C82.61 62.00 81.87 59.47 80.87 57.46 "
    "C79.01 53.70 76.79 50.03 75.18 46.15 C74.19 43.80 73.10 40.69 71.48 38.74 "
    "C70.49 39.16 70.36 39.97 69.92 40.86 L66.94 46.90 "
    "C64.88 51.16 62.82 55.59 60.44 59.65 C59.68 60.95 59.29 63.07 57.97 63.93 "
    "C57.37 64.32 56.35 64.14 55.67 64.14 L50.67 64.14 "
    "C48.89 64.14 46.41 64.57 44.83 63.77 C44.87 61.96 45.96 60.37 46.81 58.79 "
    "L49.84 52.80 C52.50 47.56 55.05 42.24 57.88 37.08 "
    "C59.83 33.54 61.13 29.58 63.44 26.23 C67.04 25.57 71.02 26.04 74.69 26.01 "
    "C75.88 26.00 77.95 25.66 78.99 26.32 C80.12 27.04 80.75 28.68 81.19 29.87 "
    "C81.77 31.44 82.62 33.17 83.43 34.63 C87.76 42.46 91.25 50.66 95.25 58.61 "
    "L101.19 70.93 C101.80 72.24 103.36 74.17 102.71 75.43 Z"
)
_MARK_PATH_C = (
    "M49.92 36.68 C49.68 37.99 48.80 39.19 48.18 40.38 "
    "C46.96 42.73 45.96 45.30 44.41 47.46 C43.24 47.40 42.08 46.70 40.91 46.64 "
    "C35.27 46.31 30.01 47.22 25.82 51.30 C18.39 58.54 19.17 70.55 26.82 77.23 "
    "C28.40 78.61 30.38 80.04 32.44 80.59 C34.33 81.10 36.41 81.59 38.40 81.56 "
    "C45.88 81.47 51.29 76.44 57.27 72.76 C61.60 70.09 65.61 67.33 70.29 65.26 "
    "C75.76 62.85 82.33 62.73 87.80 65.02 C88.29 65.23 88.86 65.06 89.35 65.27 "
    "C91.71 66.26 93.62 67.85 95.81 69.03 C98.33 70.38 100.65 73.33 102.30 75.58 "
    "C102.91 76.42 103.97 76.97 104.46 77.90 C106.02 80.83 107.25 83.92 108.75 86.89 "
    "C109.85 89.07 111.17 91.32 111.97 93.61 C110.54 94.32 108.37 93.97 106.72 93.96 "
    "L100.96 94.00 C100.19 94.00 99.12 94.15 98.44 93.69 "
    "C97.72 93.19 97.33 91.87 97.03 91.08 C96.48 89.61 95.67 88.08 94.93 86.68 "
    "C92.27 81.56 88.08 76.77 81.94 76.18 C71.35 75.17 63.93 84.45 55.31 89.04 "
    "C49.93 91.90 44.29 93.88 38.15 94.02 C25.46 94.31 13.88 85.36 9.62 73.67 "
    "C8.92 71.73 8.74 69.80 8.45 67.79 C6.04 51.04 18.67 35.57 35.40 34.09 "
    "C39.12 33.76 42.40 34.15 45.95 35.05 C47.32 35.39 48.84 35.76 49.92 36.68 Z"
)
_MARK_PATH_SHADOW = "M68 82 C78 73 94 74 108 98 L90 98 C83 84 74 83 68 82 Z"


def _build_inline_brand_svg(uid: str, cls: str) -> str:
    """Build CSS-variable reactive Approved #02 Folded C-A Monogram SVG with unique def IDs."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" fill="none" '
        f'class="{cls}" role="img" aria-label="CostAnatomy logo">'
        "<defs>"
        f'<linearGradient id="ca-cr-{uid}" x1="70" y1="28" x2="94" y2="74" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="var(--ca-accent-deep)"/>'
        '<stop offset="55%" stop-color="var(--ca-accent-mid)"/>'
        '<stop offset="100%" stop-color="var(--ca-accent-base)"/>'
        "</linearGradient>"
        f'<linearGradient id="ca-cf-{uid}" x1="74" y1="24" x2="48" y2="66" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="var(--ca-accent-light)"/>'
        '<stop offset="100%" stop-color="var(--ca-accent-base)"/>'
        "</linearGradient>"
        f'<linearGradient id="ca-rb-{uid}" x1="12" y1="36" x2="108" y2="96" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="var(--ca-ribbon-start)"/>'
        '<stop offset="100%" stop-color="var(--ca-ribbon-end)"/>'
        "</linearGradient>"
        f'<linearGradient id="ca-sh-{uid}" x1="76" y1="74" x2="104" y2="96" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="var(--ca-shadow-col)" stop-opacity="0.38"/>'
        '<stop offset="62%" stop-color="var(--ca-shadow-col)" stop-opacity="0.16"/>'
        '<stop offset="100%" stop-color="var(--ca-shadow-col)" stop-opacity="0"/>'
        "</linearGradient>"
        f'<clipPath id="ca-fl-{uid}"><polygon points="0,0 76.2,0 76.2,25.5 57.5,65.5 0,65.5"/></clipPath>'
        f'<clipPath id="ca-wv-{uid}"><path d="{_MARK_PATH_C}"/></clipPath>'
        "</defs>"
        "<g>"
        f'<path fill-rule="evenodd" fill="url(#ca-cr-{uid})" d="{_MARK_PATH_A}"/>'
        f'<path fill-rule="evenodd" fill="url(#ca-cf-{uid})" clip-path="url(#ca-fl-{uid})" d="{_MARK_PATH_A}"/>'
        f'<path fill-rule="evenodd" fill="url(#ca-rb-{uid})" d="{_MARK_PATH_C}"/>'
        f'<path clip-path="url(#ca-wv-{uid})" fill="url(#ca-sh-{uid})" d="{_MARK_PATH_SHADOW}"/>'
        "</g></svg>"
    )


LOGO_SVG_HEADER = _build_inline_brand_svg("hdr", "nav-logo-mark")
LOGO_SVG_FOOTER = _build_inline_brand_svg("ftr", "ftr-logo-mark")

_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" fill="none">'
    "<defs>"
    '<linearGradient id="fr" x1="70" y1="28" x2="94" y2="74" gradientUnits="userSpaceOnUse">'
    '<stop offset="0%" stop-color="#7C350C"/><stop offset="55%" stop-color="#C55F1D"/>'
    '<stop offset="100%" stop-color="#DC7832"/></linearGradient>'
    '<linearGradient id="ff" x1="74" y1="24" x2="48" y2="66" gradientUnits="userSpaceOnUse">'
    '<stop offset="0%" stop-color="#F7AC6F"/><stop offset="100%" stop-color="#DE762E"/></linearGradient>'
    '<linearGradient id="fb" x1="12" y1="36" x2="108" y2="96" gradientUnits="userSpaceOnUse">'
    '<stop offset="0%" stop-color="#FAF7F2"/><stop offset="100%" stop-color="#EBE4DA"/></linearGradient>'
    '<clipPath id="fc"><polygon points="0,0 76.2,0 76.2,25.5 57.5,65.5 0,65.5"/></clipPath>'
    "</defs>"
    '<rect width="100" height="100" rx="22" fill="#11100E"/>'
    '<g transform="translate(8,8) scale(0.7)">'
    f'<path fill-rule="evenodd" fill="url(#fr)" d="{_MARK_PATH_A}"/>'
    f'<path fill-rule="evenodd" fill="url(#ff)" clip-path="url(#fc)" d="{_MARK_PATH_A}"/>'
    f'<path fill-rule="evenodd" fill="url(#fb)" d="{_MARK_PATH_C}"/>'
    "</g></svg>"
)
FAVICON_DATA_URI = "data:image/svg+xml," + quote(_FAVICON_SVG, safe=",/:")

_IC_TRANSLATE = (
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/>'
    '<path d="m22 22-5-10-5 10"/><path d="M14 18h6"/></svg>'
)
_IC_SUN = (
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41'
    'M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>'
)
_IC_MOON = (
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>'
)
_IC_RESET = (
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>'
)
_IC_PRINT = (
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
    '<path d="M6 9V3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v6"/>'
    '<rect x="6" y="14" width="12" height="8" rx="1"/></svg>'
)
_IC_PEEL = (
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="m2 2 20 20"/><path d="M12.83 2.18a2 2 0 0 0-1.66 0L7.5 3.85"/>'
    '<path d="m22 10-8.97-4.15"/><path d="M2 10l10 4.62 3.16-1.46"/>'
    '<path d="M2 15l10 4.62 6.08-2.81"/></svg>'
)
_IC_CHEV = (
    '<svg class="acc-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="m6 9 6 6 6-6"/></svg>'
)


def _clean_text(val: Any) -> str:
    return html.escape(
        str("" if val is None else val)
        .replace("\u2014", "-")
        .replace("\u2028", " ")
        .replace("\u2029", " ")
    )


_THMANYAH_FONT_SPECS: tuple[tuple[str, str, str], ...] = (
    ("Thmanyah Serif Display", "300", "thmanyahserifdisplay-Light"),
    ("Thmanyah Serif Display", "400", "thmanyahserifdisplay-Regular"),
    ("Thmanyah Serif Display", "500", "thmanyahserifdisplay-Medium"),
    ("Thmanyah Serif Display", "600 700", "thmanyahserifdisplay-Bold"),
    ("Thmanyah Serif Display", "900", "thmanyahserifdisplay-Black"),
    ("Thmanyah Sans", "300", "thmanyahsans-Light"),
    ("Thmanyah Sans", "400", "thmanyahsans-Regular"),
    ("Thmanyah Sans", "500", "thmanyahsans-Medium"),
    ("Thmanyah Sans", "600 700", "thmanyahsans-Bold"),
    ("Thmanyah Serif Text", "300", "thmanyahseriftext-Light"),
    ("Thmanyah Serif Text", "400", "thmanyahseriftext-Regular"),
    ("Thmanyah Serif Text", "500", "thmanyahseriftext-Medium"),
    ("Thmanyah Serif Text", "600 700", "thmanyahseriftext-Bold"),
)
_MAX_WOFF2_FILE_BYTES = 2 * 1024 * 1024
_WOFF2_MAGIC = b"wOF2"
_FONT_FACE_CACHE: dict[str, str] = {}


def _read_valid_confined_woff2(woff_path: Path, base_resolved: Path) -> bytes | None:
    """Read an allowlisted WOFF2 font file strictly confined to base_resolved (rejecting symlinks and non-wOF2 files)."""
    try:
        if woff_path.is_symlink():
            return None
        lst = os.lstat(woff_path)
        if not stat.S_ISREG(lst.st_mode) or lst.st_size < 4 or lst.st_size > _MAX_WOFF2_FILE_BYTES:
            return None
        resolved_file = woff_path.resolve()
        if not resolved_file.is_relative_to(base_resolved):
            return None
        open_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        fd = os.open(woff_path, open_flags)
        try:
            fst = os.fstat(fd)
            if not stat.S_ISREG(fst.st_mode) or fst.st_size < 4 or fst.st_size > _MAX_WOFF2_FILE_BYTES:
                return None
            fh = os.fdopen(fd, "rb")
            fd = -1
            with fh:
                raw = fh.read(_MAX_WOFF2_FILE_BYTES + 1)
        finally:
            if fd >= 0:
                os.close(fd)
    except OSError:
        return None
    if len(raw) < 4 or len(raw) > _MAX_WOFF2_FILE_BYTES or raw[:4] != _WOFF2_MAGIC:
        return None
    return raw


def _dir_has_thmanyah_woff2(candidate: Path) -> bool:
    if candidate.is_symlink() or not candidate.is_dir():
        return False
    base_resolved = candidate.resolve()
    for _, _, stem in _THMANYAH_FONT_SPECS:
        fp = candidate / f"{stem}.woff2"
        if _read_valid_confined_woff2(fp, base_resolved) is not None:
            return True
    return False


def _resolve_thmanyah_font_dir(font_dir: str | Path | None) -> Path | None:
    if font_dir is not None:
        explicit = Path(font_dir).expanduser()
        if explicit.is_symlink():
            raise ValueError(f"Thmanyah font directory must not be a symlink: {explicit}")
        if not explicit.is_dir():
            raise FileNotFoundError(f"Thmanyah font directory not found: {explicit}")
        return explicit.resolve()

    candidates: list[Path] = []
    for env_key in ("COSTANATOMY_THMANYAH_FONT_DIR", "COSTANATOMY_FONT_DIR"):
        raw_env = os.environ.get(env_key, "").strip()
        if raw_env:
            candidates.append(Path(raw_env).expanduser())

    try:
        home = Path.home()
        candidates.extend(
            (
                home / ".local" / "share" / "fonts" / "thmanyah",
                home / ".local" / "share" / "fonts",
                home / "Library" / "Fonts" / "thmanyah",
                home / "Library" / "Fonts",
            )
        )
    except (RuntimeError, OSError):
        home = None
    candidates.extend(
        (
            Path("/usr/local/share/fonts/thmanyah"),
            Path("/usr/share/fonts/thmanyah"),
        )
    )
    for cand in candidates:
        try:
            if _dir_has_thmanyah_woff2(cand):
                return cand.resolve()
        except OSError:
            continue
    return None


def _build_thmanyah_font_face_css(font_dir: str | Path | None = None) -> str:
    resolved = _resolve_thmanyah_font_dir(font_dir)
    cache_key = str(resolved) if resolved is not None else "__local_only__"
    cached = _FONT_FACE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    rules: list[str] = []
    for family, weight, stem in _THMANYAH_FONT_SPECS:
        data_src = ""
        display_mode = "swap"
        if resolved is not None:
            woff_path = resolved / f"{stem}.woff2"
            raw_woff = _read_valid_confined_woff2(woff_path, resolved)
            if raw_woff is not None:
                b64 = base64.b64encode(raw_woff).decode("ascii")
                data_src = f', url("data:font/woff2;base64,{b64}") format("woff2")'
                display_mode = "block"
        urange = (
            " unicode-range: U+0000-00B1, U+00B4-206F, U+20A0-10FFFF;"
            if family == "Thmanyah Serif Display"
            else ""
        )
        rules.append(
            f'  @font-face {{ font-family: "{family}"; '
            f'src: local("{family}"), local("{stem}"){data_src}; '
            f"font-weight: {weight}; font-style: normal; font-display: {display_mode};{urange} }}"
        )

    css_block = "\n".join(rules)
    if len(_FONT_FACE_CACHE) >= 8:
        _FONT_FACE_CACHE.clear()
    _FONT_FACE_CACHE[cache_key] = css_block
    return css_block


def export_to_html(
    result: dict[str, Any],
    output_path: str | Path,
    font_dir: str | Path | None = None,
) -> Path:
    proj = result["project"]
    is_rtl = bool(proj.get("is_rtl", False))
    html_lang = "ar" if is_rtl else "en"
    html_dir = "rtl" if is_rtl else "ltr"

    safe_json = _safe_embed_json(result)
    thmanyah_font_css = _build_thmanyah_font_face_css(font_dir)

    title_clean = _clean_text(proj.get("item_name", "Rate Build-Up"))
    author_clean = _clean_text(AUTHOR_NAME)
    generator_clean = _clean_text(TOOL_LABEL)
    copyright_clean = _clean_text(COPYRIGHT_NOTICE)
    website_url_clean = _clean_text(WEBSITE_URL)
    website_host_clean = _clean_text(WEBSITE_HOST)
    ftr_prefix_en = f"{TOOL_LABEL} · © {COPYRIGHT_YEAR} {AUTHOR_NAME} · "
    ftr_prefix_ar = f"{TOOL_LABEL} · جميع الحقوق محفوظة © {COPYRIGHT_YEAR} {AUTHOR_NAME_AR} · "
    ftr_note_en = f"{EDITION_EN} · 100% deterministic fixed-point arithmetic parity"
    ftr_note_ar = f"{EDITION_AR} · حسابات حتمية متطابقة 100% بدون أي تقريب عشوائي"
    initial_lang_btn_label = "EN" if is_rtl else "AR"

    page = f"""<!DOCTYPE html>
<html lang="{html_lang}" dir="{html_dir}" class="dark">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; font-src data:;"/>
<meta name="color-scheme" content="dark light"/>
<meta name="author" content="{author_clean}"/>
<meta name="generator" content="{generator_clean}"/>
<meta name="copyright" content="{copyright_clean}"/>
<link rel="icon" type="image/svg+xml" href="{FAVICON_DATA_URI}"/>
<title>CostAnatomy - {title_clean}</title>
<style>
{thmanyah_font_css}
  :root {{
    color-scheme: light;
    --bg: #FAF8F5;
    --surface: #FFFFFF;
    --stage: #FFFFFF;
    --well: #F3EFEA;
    --surface-low: #F3EFEA;
    --surface-mid: #EBE5DD;
    --fg: #1C1917;
    --fg-muted: #57534E;
    --fg-subtle: #78716C;
    --primary: #C45C3A;
    --primary-hover: #A34527;
    --on-primary: #FAF8F5;
    --accent: #C45C3A;
    --accent-soft: rgba(196, 92, 58, 0.10);
    --accent-soft-bar: rgba(196, 92, 58, 0.28);
    --success: #10B981;
    --success-ink: #15803D;
    --success-soft: rgba(16, 185, 129, 0.10);
    --warning: #C45C3A;
    --warm-amber: #A94A10;
    --hairline: rgba(28, 25, 23, 0.09);
    --hairline-soft: rgba(28, 25, 23, 0.06);
    --hairline-input: rgba(28, 25, 23, 0.14);
    --hover-ghost: rgba(28, 25, 23, 0.05);
    --hover-row: rgba(28, 25, 23, 0.025);
    --bezel-bg: rgba(28, 25, 23, 0.03);
    --bezel-ring: rgba(28, 25, 23, 0.06);
    --specular-top: rgba(28, 25, 23, 0.07);
    --stage-shadow: 0 20px 60px -24px rgba(28, 25, 23, 0.14);
    --header-bg: rgba(250, 248, 245, 0.78);
    --header-border: rgba(28, 25, 23, 0.07);
    --header-shadow: 0 4px 20px -8px rgba(28, 25, 23, 0.07);
    --header-scrolled-bg: rgba(255, 255, 255, 0.88);
    --header-scrolled-border: rgba(28, 25, 23, 0.10);
    --header-scrolled-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.82), 0 14px 36px -12px rgba(28, 25, 23, 0.14);
    --horizon-glow: radial-gradient(ellipse 75% 55% at 50% 0%, rgba(196, 92, 58, 0.08) 0%, rgba(163, 69, 39, 0.02) 52%, transparent 80%);
    --ca-accent-deep: #6D2B07;
    --ca-accent-mid: #A94A10;
    --ca-accent-base: #C45C3A;
    --ca-accent-light: #E88238;
    --ca-ribbon-start: #29231F;
    --ca-ribbon-end: #14110F;
    --ca-shadow-col: #000000;
    --font-display: "Aleo", "Newsreader", "Iowan Old Style", "Palatino Linotype", Georgia, serif;
    --font-body: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    --font-mono: "JetBrains Mono", "JetBrainsMono Nerd Font", "IBM Plex Mono", "Thmanyah Sans", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}

  html.dark {{
    color-scheme: dark;
    --bg: #11100E;
    --surface: #181614;
    --stage: #151311;
    --well: #0D0C0B;
    --surface-low: #1D1B18;
    --surface-mid: #24211D;
    --fg: #F3EFEA;
    --fg-muted: #9E9890;
    --fg-subtle: #78716C;
    --primary: #D97757;
    --primary-hover: #C45C3A;
    --on-primary: #0B0A0A;
    --accent: #D97757;
    --accent-soft: rgba(217, 119, 87, 0.14);
    --accent-soft-bar: rgba(217, 119, 87, 0.30);
    --success: #22C55E;
    --success-ink: #22C55E;
    --success-soft: rgba(34, 197, 94, 0.12);
    --warning: #D97757;
    --warm-amber: #E59A5E;
    --hairline: rgba(255, 255, 255, 0.08);
    --hairline-soft: rgba(255, 255, 255, 0.06);
    --hairline-input: rgba(255, 255, 255, 0.11);
    --hover-ghost: rgba(255, 255, 255, 0.06);
    --hover-row: rgba(255, 255, 255, 0.025);
    --bezel-bg: rgba(255, 255, 255, 0.025);
    --bezel-ring: rgba(255, 255, 255, 0.07);
    --specular-top: rgba(255, 255, 255, 0.16);
    --stage-shadow: 0 24px 80px -24px rgba(0, 0, 0, 0.65);
    --header-bg: rgba(17, 16, 14, 0.68);
    --header-border: rgba(255, 255, 255, 0.07);
    --header-shadow: 0 8px 24px -12px rgba(0, 0, 0, 0.35);
    --header-scrolled-bg: rgba(23, 21, 19, 0.86);
    --header-scrolled-border: rgba(255, 255, 255, 0.10);
    --header-scrolled-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08), 0 18px 46px -12px rgba(0, 0, 0, 0.72);
    --horizon-glow: radial-gradient(ellipse 75% 55% at 50% 0%, rgba(196, 92, 58, 0.19) 0%, rgba(124, 53, 12, 0.06) 52%, transparent 80%);
    --ca-accent-deep: #7C350C;
    --ca-accent-mid: #C55F1D;
    --ca-accent-base: #DC7832;
    --ca-accent-light: #F7AC6F;
    --ca-ribbon-start: #FAF7F2;
    --ca-ribbon-end: #EBE4DA;
    --ca-shadow-col: #7E6F60;
  }}

  *, *::before, *::after {{ box-sizing: border-box; }}
  [hidden] {{ display: none !important; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    background-color: var(--bg);
    color: var(--fg);
    font-family: var(--font-body);
    font-size: 14px;
    line-height: 1.55;
    font-variant-numeric: tabular-nums;
    overflow-x: hidden;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    transition: background-color 200ms ease, color 200ms ease;
  }}

  html[lang="ar"] h1,
  html[lang="ar"] h2,
  html[lang="ar"] h3,
  html[lang="ar"] h2.display-h2,
  html[lang="ar"] .section-h2-sm,
  html[lang="ar"] .font-display,
  [dir="rtl"] h1,
  [dir="rtl"] h2,
  [dir="rtl"] h3 {{
    font-family: "Thmanyah Serif Display", "Thmanyah Sans", Georgia, serif !important;
    font-feature-settings: "ss01" 1, "swsh" 1 !important;
    font-weight: 700;
    font-synthesis: none;
    letter-spacing: normal !important;
    line-height: 1.40 !important;
  }}
  html[lang="ar"],
  [dir="rtl"] {{
    --font-display: "Thmanyah Serif Display", "Thmanyah Sans", Georgia, serif;
    --font-body: "Thmanyah Sans", system-ui, -apple-system, sans-serif;
    --font-mono: "Thmanyah Sans", "JetBrains Mono", "JetBrainsMono Nerd Font", "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}
  html[lang="ar"] .audit-pill,
  html[lang="ar"] .pillar-step-hdr,
  html[lang="ar"] .kpi-big,
  [dir="rtl"] .audit-pill,
  [dir="rtl"] .pillar-step-hdr,
  [dir="rtl"] .kpi-big {{
    letter-spacing: 0;
  }}
  html[lang="ar"] body,
  html[lang="ar"] button,
  html[lang="ar"] input,
  html[lang="ar"] select,
  html[lang="ar"] textarea {{
    font-family: "Thmanyah Sans", system-ui, -apple-system, sans-serif;
    letter-spacing: normal !important;
  }}
  html[lang="ar"] h1 {{ font-size: 26px; }}
  @media (min-width: 768px) {{
    html[lang="ar"] h1 {{ font-size: 34px; }}
  }}

  .mono {{
    font-family: var(--font-mono) !important;
    font-variant-numeric: tabular-nums;
  }}
  .tabular {{ font-variant-numeric: tabular-nums; }}
  .ltr-num {{
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
  }}

  :focus-visible {{
    outline: 2px solid #D97757;
    outline-offset: 2px;
  }}

  .page-wrap {{
    min-height: 100vh;
    width: 100%;
    display: flex;
    flex-direction: column;
    background-image: var(--horizon-glow);
    background-repeat: no-repeat;
  }}

  /* Morphing Floating Glass Topbar (ZERO borders/circles/boxes on utility icon buttons) */
  #site-header {{
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    z-index: 50;
    width: 100%;
    pointer-events: none;
    display: flex;
    justify-content: center;
    padding: 16px 24px 0;
    transition: padding 420ms cubic-bezier(0.22, 1, 0.36, 1);
  }}
  #site-header-inner {{
    pointer-events: auto;
    width: 100%;
    max-width: 1152px;
    height: 60px;
    padding-inline: 24px;
    border-radius: 16px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    background-color: var(--header-bg);
    border: 1px solid var(--header-border);
    box-shadow: var(--header-shadow);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    transition:
      max-width 480ms cubic-bezier(0.22, 1, 0.36, 1),
      height 420ms cubic-bezier(0.22, 1, 0.36, 1),
      padding 420ms cubic-bezier(0.22, 1, 0.36, 1),
      border-radius 480ms cubic-bezier(0.22, 1, 0.36, 1),
      background-color 360ms ease,
      border-color 360ms ease,
      box-shadow 420ms ease;
  }}
  #site-header[data-scrolled="true"] {{
    padding-top: 10px;
  }}
  #site-header[data-scrolled="true"] #site-header-inner {{
    max-width: 880px;
    height: 48px;
    padding-inline: 16px;
    border-radius: 9999px;
    background-color: var(--header-scrolled-bg);
    border-color: var(--header-scrolled-border);
    box-shadow: var(--header-scrolled-shadow);
    backdrop-filter: blur(20px) saturate(160%);
    -webkit-backdrop-filter: blur(20px) saturate(160%);
  }}
  html.dark #site-header[data-scrolled="true"] #site-header-inner {{
    border-top-color: rgba(255, 255, 255, 0.18);
  }}
  .nav-brand {{
    display: flex;
    align-items: center;
    gap: 10px;
    flex-shrink: 0;
    white-space: nowrap;
    min-width: 0;
  }}
  .nav-logo-mark {{
    width: 32px;
    height: 32px;
    flex-shrink: 0;
    display: block;
    transition: width 420ms cubic-bezier(0.22, 1, 0.36, 1), height 420ms cubic-bezier(0.22, 1, 0.36, 1);
  }}
  #site-header[data-scrolled="true"] .nav-logo-mark {{
    width: 26px;
    height: 26px;
  }}
  .nav-wordmark {{
    font-size: 15px;
    font-weight: 600;
    letter-spacing: -0.02em;
    color: var(--fg);
  }}
  .nav-tag {{
    font-size: 12px;
    color: var(--fg-muted);
    padding-inline-start: 6px;
    white-space: nowrap;
  }}
  .nav-actions {{
    display: flex;
    align-items: center;
    gap: 4px;
    flex-shrink: 0;
    white-space: nowrap;
  }}
  /* Strictly borderless & frameless utility icon controls */
  .nav-util-btn {{
    appearance: none;
    border: none;
    background: transparent;
    color: var(--fg-muted);
    height: 32px;
    padding: 0 8px;
    border-radius: 8px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
    font-family: inherit;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    white-space: nowrap;
    transition: color 180ms ease, background-color 180ms ease;
  }}
  .nav-util-btn.icon-only {{
    width: 32px;
    padding: 0;
  }}
  .nav-util-btn:hover {{
    color: var(--fg);
    background-color: var(--hover-ghost);
  }}
  .nav-cta-btn {{
    appearance: none;
    border: none;
    height: 34px;
    padding-inline: 16px;
    margin-inline-start: 4px;
    border-radius: 9999px;
    background-color: var(--primary);
    color: var(--on-primary);
    font-family: inherit;
    font-size: 13px;
    font-weight: 500;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    cursor: pointer;
    white-space: nowrap;
    flex-shrink: 0;
    transition:
      height 360ms cubic-bezier(0.22, 1, 0.36, 1),
      padding 360ms cubic-bezier(0.22, 1, 0.36, 1),
      background-color 180ms ease,
      color 180ms ease;
  }}
  .nav-cta-btn:hover {{
    background-color: var(--primary-hover);
    color: #FAF8F5;
  }}
  #site-header[data-scrolled="true"] .nav-cta-btn {{
    height: 30px;
    padding-inline: 14px;
  }}
  .ic {{
    width: 15px;
    height: 15px;
    display: block;
    flex-shrink: 0;
  }}

  /* Main Editorial Container */
  main {{
    flex: 1 1 auto;
    width: 100%;
    padding: 108px 24px 56px;
  }}
  .container {{
    max-width: 1152px;
    margin: 0 auto;
    width: 100%;
    display: flex;
    flex-direction: column;
    gap: 40px;
  }}

  /* Editorial Horizon Header */
  .hero-section {{
    display: flex;
    flex-direction: column;
    gap: 22px;
  }}
  .hero-kicker {{
    margin: 0;
    font-size: 11.5px;
    font-weight: 500;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--accent);
  }}
  html[lang="ar"] .hero-kicker {{
    letter-spacing: 0;
    text-transform: none;
    font-size: 12.5px;
  }}
  h1 {{
    margin: 0;
    font-family: var(--font-display);
    font-size: 40px;
    font-weight: 400;
    line-height: 1.16;
    letter-spacing: -0.02em;
    color: var(--fg);
    max-width: 920px;
    text-wrap: balance;
  }}
  .meta-strip {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 24px;
    font-size: 13px;
    color: var(--fg-muted);
  }}
  .meta-pair {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }}
  .meta-lbl {{
    color: var(--fg);
    font-weight: 500;
  }}
  .spec-stripe {{
    border-inline-start: 2px solid var(--primary);
    padding-inline-start: 16px;
    padding-block: 4px;
    font-size: 13px;
    line-height: 1.6;
    color: var(--fg-muted);
    text-align: start;
  }}

  /* Open Hairline 4-KPI Strip */
  .kpi-strip {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    border-top: 1px solid var(--hairline);
    border-bottom: 1px solid var(--hairline);
    padding-block: 22px;
  }}
  .kpi-cell {{
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding-inline: 22px;
    border-inline-start: 1px solid var(--hairline);
  }}
  .kpi-cell:first-child {{
    padding-inline-start: 0;
    border-inline-start: none;
  }}
  .kpi-cell:last-child {{
    padding-inline-end: 0;
  }}
  .kpi-lbl {{
    font-size: 12px;
    font-weight: 500;
    color: var(--fg-muted);
  }}
  .kpi-big {{
    font-family: var(--font-display);
    font-size: 30px;
    font-weight: 400;
    line-height: 1.2;
    letter-spacing: -0.02em;
    color: var(--accent);
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px;
  }}
  .kpi-big.saving {{
    color: var(--success-ink);
  }}
  .kpi-mid {{
    font-family: var(--font-mono);
    font-size: 17px;
    font-weight: 600;
    line-height: 1.35;
    color: var(--fg);
    margin-top: 4px;
  }}
  .kpi-unit-sm {{
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 500;
    color: var(--fg-muted);
  }}
  .kpi-big .kpi-unit-sm {{
    color: inherit;
    opacity: 0.85;
  }}
  .kpi-sub {{
    font-size: 12px;
    color: var(--fg-muted);
    line-height: 1.45;
  }}

  /* Sliding-Pill Segmented Control */
  [data-slot="segmented-control"] {{
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 2px;
    padding: 4px;
    border-radius: 9999px;
    background-color: var(--surface-low);
    border: 1px solid var(--hairline);
  }}
  .seg-indicator {{
    position: absolute;
    top: 4px;
    bottom: 4px;
    left: 0;
    right: auto;
    border-radius: 9999px;
    background-color: var(--primary);
    pointer-events: none;
    z-index: 0;
    transition: transform 220ms cubic-bezier(0.22, 1, 0.36, 1), width 220ms cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .seg-btn {{
    appearance: none;
    border: none;
    background: transparent;
    position: relative;
    z-index: 1;
    padding: 5px 14px;
    border-radius: 9999px;
    font-family: inherit;
    font-size: 12.5px;
    font-weight: 500;
    color: var(--fg-muted);
    cursor: pointer;
    white-space: nowrap;
    transition: color 180ms ease;
  }}
  .seg-btn.sm {{
    padding: 4px 12px;
    font-size: 12px;
  }}
  .seg-btn:hover {{
    color: var(--fg);
  }}
  .seg-btn.active {{
    color: var(--on-primary);
  }}

  /* Top-Lit Specular Dissection Stage */
  .stage-bezel {{
    padding: 8px;
    border-radius: 24px;
    background-color: var(--bezel-bg);
    box-shadow: inset 0 0 0 1px var(--bezel-ring);
  }}
  .stage-card {{
    position: relative;
    overflow: hidden;
    border-radius: 16px;
    background-color: var(--stage);
    border: 1px solid var(--hairline-soft);
    border-top-color: var(--specular-top);
    box-shadow: var(--stage-shadow);
    display: flex;
    flex-direction: column;
  }}
  .stage-toolbar {{
    border-bottom: 1px solid var(--hairline-soft);
    padding: 12px 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }}
  .peel-btn {{
    appearance: none;
    border: none;
    background: transparent;
    color: var(--accent);
    padding: 6px 12px;
    border-radius: 8px;
    font-family: inherit;
    font-size: 12.5px;
    font-weight: 500;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    cursor: pointer;
    transition: background-color 180ms ease, color 180ms ease;
  }}
  .peel-btn:hover {{
    background-color: var(--hover-ghost);
  }}
  .peel-btn[aria-pressed="true"] {{
    color: var(--success-ink);
    background-color: var(--success-soft);
  }}

  .stage-body {{
    padding: 24px;
    display: grid;
    grid-template-columns: minmax(0, 5fr) minmax(0, 3fr) minmax(0, 4fr);
    gap: 24px;
    align-items: center;
  }}
  .diagram-well {{
    border-radius: 16px;
    background-color: var(--well);
    box-shadow: inset 0 0 0 1px var(--hairline-soft);
    padding: 16px;
    min-height: 280px;
    display: flex;
    align-items: center;
    justify-content: center;
    direction: ltr;
  }}
  .donut-col {{
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 10px;
  }}
  .donut-well {{
    width: 184px;
    height: 184px;
    display: flex;
    align-items: center;
    justify-content: center;
    direction: ltr;
  }}
  .peel-note {{
    font-size: 11px;
    text-align: center;
    color: var(--fg-muted);
    line-height: 1.4;
  }}
  .peel-note.active {{
    color: var(--success-ink);
  }}
  .inspector-col {{
    display: flex;
    flex-direction: column;
    gap: 12px;
    min-width: 0;
  }}
  .inspector-head {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }}
  .inspector-title {{
    font-size: 14px;
    font-weight: 600;
    color: var(--fg);
    line-height: 1.38;
  }}
  .inspector-total {{
    font-size: 13.5px;
    font-weight: 500;
    color: var(--accent);
    text-align: end;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .inspector-items {{
    border-top: 1px solid var(--hairline-soft);
    border-bottom: 1px solid var(--hairline-soft);
    display: flex;
    flex-direction: column;
  }}
  .inspector-row {{
    padding: 8px 0;
    border-top: 1px solid var(--hairline-soft);
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
    font-size: 12px;
  }}
  .inspector-row:first-child {{
    border-top: none;
  }}
  .inspector-row-name {{
    color: var(--fg-muted);
    line-height: 1.4;
  }}
  .inspector-row-val {{
    color: var(--fg);
    white-space: nowrap;
    flex-shrink: 0;
  }}

  /* Interactive 6-Pillar Hairline Strip */
  .pillar-strip {{
    border-top: 1px solid var(--hairline-soft);
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }}
  .pillar-cell {{
    appearance: none;
    border: none;
    border-inline-start: 1px solid var(--hairline-soft);
    background: transparent;
    padding: 14px 14px 15px;
    text-align: start;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 4px;
    min-width: 0;
    transition: background-color 160ms ease;
  }}
  .pillar-cell:first-child {{
    border-inline-start: none;
  }}
  .pillar-cell:hover {{
    background-color: var(--hover-row);
  }}
  .pillar-cell.active {{
    background-color: var(--accent-soft);
  }}
  .pillar-cell.peeled {{
    opacity: 0.52;
  }}
  .pillar-cell-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11px;
    color: var(--fg-muted);
    direction: ltr;
  }}
  .pillar-cell.active .pillar-cell-code {{
    color: var(--accent);
    font-weight: 600;
  }}
  .pillar-cell-val {{
    font-size: 14px;
    font-weight: 500;
    color: var(--fg);
    margin-top: 2px;
  }}
  .pillar-cell-sub {{
    font-size: 10.5px;
    color: var(--fg-muted);
  }}
  .pillar-cell-name {{
    font-size: 11px;
    color: var(--fg-muted);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }}

  .svg-ink {{ color: var(--fg); }}
  .svg-muted {{ color: var(--fg-muted); }}
  .svg-accent {{ color: var(--accent); }}
  .svg-amber {{ color: var(--warm-amber); }}
  .svg-success {{ color: var(--success-ink); }}
  .svg-hit {{
    cursor: pointer;
    transition: opacity 180ms ease, transform 240ms cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .svg-hit:hover {{ opacity: 1 !important; }}

  /* Open Hairline 2-Column Decision Panel */
  .decision-panel {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 40px;
    padding-bottom: 28px;
    border-bottom: 1px solid var(--hairline);
  }}
  .decision-col {{
    display: flex;
    flex-direction: column;
    gap: 16px;
    min-width: 0;
  }}
  .decision-head {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .section-h2-sm {{
    margin: 0;
    font-size: 16px;
    font-weight: 600;
    letter-spacing: -0.015em;
    color: var(--fg);
  }}
  .exec-bars {{
    display: flex;
    flex-direction: column;
    gap: 14px;
  }}
  .exec-item {{
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}
  .exec-item-head {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
    font-size: 13px;
  }}
  .exec-bar-track {{
    width: 100%;
    height: 7px;
    border-radius: 9999px;
    background-color: var(--hairline);
    overflow: hidden;
  }}
  .exec-bar-fill {{
    height: 100%;
    border-radius: 9999px;
    transition: width 260ms cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .exec-foot {{
    padding-top: 10px;
    border-top: 1px solid var(--hairline-soft);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: 12.5px;
  }}
  .scale-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }}
  .scale-card {{
    appearance: none;
    background: transparent;
    border: 1px solid var(--hairline);
    border-radius: 16px;
    padding: 14px;
    text-align: start;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 4px;
    transition: border-color 180ms ease, background-color 180ms ease;
  }}
  .scale-card:hover {{
    background-color: var(--hover-row);
    border-color: var(--hairline-input);
  }}
  .scale-card.active {{
    border-color: var(--primary);
    background-color: var(--accent-soft);
  }}
  .scale-lbl {{
    font-size: 12px;
    font-weight: 500;
    color: var(--fg-muted);
  }}
  .scale-qty {{
    font-size: 11.5px;
    color: var(--fg-muted);
  }}
  .scale-rate {{
    font-size: 14px;
    font-weight: 600;
    color: var(--fg);
    margin-top: 4px;
  }}
  .scale-delta {{
    font-size: 11px;
    color: var(--fg-muted);
  }}

  /* Interactive First-Principles Rate Ledger */
  .ledger-section {{
    display: flex;
    flex-direction: column;
    gap: 20px;
  }}
  .ledger-head {{
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
  }}
  h2.display-h2 {{
    margin: 0;
    font-family: var(--font-display);
    font-size: 30px;
    font-weight: 400;
    line-height: 1.2;
    letter-spacing: -0.02em;
    color: var(--fg);
  }}
  .ledger-sub {{
    margin: 4px 0 0;
    font-size: 13.5px;
    color: var(--fg-muted);
  }}
  .ledger-controls {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }}
  .ledger-accordions {{
    border-top: 1px solid var(--hairline);
    border-bottom: 1px solid var(--hairline);
  }}
  details.ca-accordion {{
    border-top: 1px solid var(--hairline);
  }}
  details.ca-accordion:first-child {{
    border-top: none;
  }}
  details.ca-accordion > summary {{
    list-style: none;
    cursor: pointer;
    padding: 14px 8px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    user-select: none;
    transition: background-color 160ms ease;
  }}
  details.ca-accordion > summary::-webkit-details-marker {{
    display: none;
  }}
  details.ca-accordion > summary:hover {{
    background-color: var(--hover-row);
  }}
  .acc-left {{
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }}
  .acc-code {{
    font-size: 11.5px;
    font-weight: 500;
    color: var(--accent);
    flex-shrink: 0;
  }}
  .acc-title {{
    font-size: 14px;
    font-weight: 600;
    color: var(--fg);
  }}
  .acc-right {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    font-size: 13px;
    color: var(--fg-muted);
    flex-shrink: 0;
  }}
  .acc-right strong {{
    color: var(--fg);
    font-weight: 500;
  }}
  .acc-chev {{
    width: 16px;
    height: 16px;
    color: var(--fg-muted);
    flex-shrink: 0;
    transition: transform 200ms ease;
  }}
  details.ca-accordion[open] > summary .acc-chev {{
    transform: rotate(180deg);
  }}

  /* Clean Editorial Table & Recessed Numeric Inputs */
  .table-wrap {{
    width: 100%;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    padding-bottom: 12px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 12.5px;
  }}
  th, td {{
    padding: 9px 10px;
    border-bottom: 1px solid var(--hairline-soft);
    text-align: start;
    vertical-align: middle;
  }}
  tbody tr:last-child td {{
    border-bottom: none;
  }}
  th {{
    font-size: 11px;
    font-weight: 500;
    color: var(--fg-muted);
    white-space: nowrap;
  }}
  tbody tr:hover td {{
    background-color: var(--hover-row);
  }}
  .num {{
    text-align: end;
    white-space: nowrap;
  }}
  .sub-note {{
    display: block;
    font-size: 11px;
    color: var(--fg-muted);
    margin-top: 2px;
  }}
  .range-pill {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    color: var(--fg-muted);
    background-color: var(--surface-low);
    border: 1px solid var(--hairline-soft);
    padding: 2px 8px;
    border-radius: 9999px;
    white-space: nowrap;
  }}
  .in-stack {{
    display: inline-flex;
    flex-direction: column;
    align-items: flex-end;
  }}
  .crew-subrow td {{
    background-color: var(--surface-low);
    font-weight: 600;
  }}
  input.num-in {{
    width: 104px;
    height: 28px;
    padding: 0 8px;
    border-radius: 6px;
    border: 1px solid var(--hairline-input);
    background-color: var(--surface-low);
    color: var(--fg);
    font-family: var(--font-mono);
    font-size: 12px;
    text-align: end;
    direction: ltr;
    unicode-bidi: isolate;
    font-variant-numeric: tabular-nums;
    -moz-appearance: textfield;
    appearance: textfield;
    transition: border-color 150ms ease, background-color 150ms ease;
  }}
  input.num-in::-webkit-outer-spin-button,
  input.num-in::-webkit-inner-spin-button {{
    -webkit-appearance: none;
    margin: 0;
  }}
  input.num-in.sm {{
    width: 82px;
  }}
  input.num-in.xs {{
    width: 72px;
  }}
  input.num-in:hover {{
    border-color: var(--primary);
  }}
  input.num-in:focus {{
    outline: 2px solid var(--primary);
    outline-offset: 1px;
    border-color: var(--primary);
  }}

  /* Bottom 12-Col Split: Sequential Equations + Audit / Sensitivity / Sources */
  .bottom-split {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 36px;
    align-items: start;
  }}
  .bottom-col {{
    display: flex;
    flex-direction: column;
    gap: 24px;
    min-width: 0;
  }}
  .eq-toggle-btn {{
    appearance: none;
    border: none;
    background: transparent;
    padding: 4px 0;
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    text-align: start;
    cursor: pointer;
    color: var(--fg);
  }}
  .eq-scroll {{
    max-height: 520px;
    overflow-y: auto;
    padding-inline-end: 4px;
    border-top: 1px solid var(--hairline-soft);
    border-bottom: 1px solid var(--hairline-soft);
  }}
  .pillar-step-hdr {{
    padding: 8px 0 4px;
    margin-top: 6px;
    font-size: 11px;
    font-weight: 600;
    color: var(--accent);
    letter-spacing: 0.02em;
  }}
  .pillar-step-hdr:first-child {{
    margin-top: 0;
  }}
  .step-row {{
    padding: 9px 0;
    border-top: 1px solid var(--hairline-soft);
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}
  .step-row:first-child {{
    border-top: none;
  }}
  .step-row.subtotal-step {{
    background-color: var(--hover-row);
    padding-inline: 8px;
    border-radius: 6px;
  }}
  .step-row.total-step {{
    background-color: var(--accent-soft);
    padding-inline: 10px;
    border-radius: 8px;
    margin-block: 4px;
  }}
  .step-top {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
  }}
  .step-name {{
    font-size: 12px;
    font-weight: 500;
    color: var(--fg);
    line-height: 1.4;
  }}
  .step-basis {{
    font-size: 11px;
    color: var(--fg-muted);
    line-height: 1.4;
  }}
  .step-eq-line {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-top: 2px;
  }}
  code.step-formula {{
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
    text-align: left;
    font-family: var(--font-mono);
    font-size: 11.5px;
    color: var(--fg);
    background: transparent;
    padding: 0;
    word-break: break-word;
  }}
  .step-row.total-step code.step-formula {{
    color: var(--accent);
    font-weight: 600;
  }}
  html[dir="rtl"] code.step-formula {{
    direction: rtl;
    text-align: right;
  }}
  .step-unit {{
    font-size: 11px;
    color: var(--fg-muted);
    white-space: nowrap;
  }}

  /* Market Gauge, Sensitivity Strip & Sources Register */
  .audit-block {{
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .audit-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .audit-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.04em;
    direction: ltr;
  }}
  .audit-pill.ok {{ color: var(--success-ink); }}
  .audit-pill.warn {{ color: var(--warning); }}
  .audit-dot {{
    width: 7px;
    height: 7px;
    border-radius: 9999px;
    background: currentColor;
  }}
  .gauge-wrap {{
    padding: 12px 0 6px;
    direction: ltr;
  }}
  .gauge-track {{
    width: 100%;
    height: 8px;
    border-radius: 9999px;
    background-color: var(--hairline);
    position: relative;
  }}
  .gauge-band {{
    position: absolute;
    inset-block: 0;
    left: 15%;
    right: 15%;
    border-radius: 9999px;
    background-color: var(--accent-soft-bar);
  }}
  .gauge-marker {{
    position: absolute;
    top: 50%;
    transform: translate(-50%, -50%);
    width: 14px;
    height: 14px;
    border-radius: 9999px;
    background-color: var(--primary);
    box-shadow: 0 0 0 4px var(--bg);
    transition: left 240ms cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .gauge-labels {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 8px;
    font-size: 11px;
    color: var(--fg-muted);
  }}
  .sens-strip {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    border-top: 1px solid var(--hairline);
    border-bottom: 1px solid var(--hairline);
    padding-block: 12px;
  }}
  .sens-cell {{
    text-align: center;
    padding-inline: 10px;
    border-inline-start: 1px solid var(--hairline);
  }}
  .sens-cell:first-child {{
    border-inline-start: none;
  }}
  .sens-k {{
    font-size: 11.5px;
    color: var(--fg-muted);
  }}
  .sens-v {{
    font-size: 14px;
    font-weight: 500;
    color: var(--fg);
    margin-top: 3px;
  }}
  .src-summary {{
    font-size: 12px;
    line-height: 1.65;
    color: var(--fg-muted);
    margin: 0;
  }}
  details.sub-drawer {{
    margin-top: 4px;
  }}
  details.sub-drawer > summary {{
    list-style: none;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 12px;
    font-weight: 500;
    color: var(--accent);
    padding: 4px 0;
  }}
  details.sub-drawer > summary::-webkit-details-marker {{
    display: none;
  }}
  details.sub-drawer[open] > summary .acc-chev {{
    transform: rotate(180deg);
  }}
  a.src-link {{
    color: var(--accent);
    text-decoration: none;
    word-break: break-all;
  }}
  a.src-link:hover {{
    text-decoration: underline;
  }}
  .status-txt.ok {{ color: var(--success-ink); font-weight: 600; }}
  .status-txt.warn {{ color: var(--warning); font-weight: 600; }}

  /* Quiet Editorial Footer */
  footer {{
    width: 100%;
    border-top: 1px solid var(--hairline-soft);
    padding: 24px;
  }}
  .footer-inner {{
    max-width: 1152px;
    margin: 0 auto;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px 20px;
  }}
  .ftr-brand-wrap {{
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .ftr-logo-mark {{
    width: 24px;
    height: 24px;
    flex-shrink: 0;
    display: block;
  }}
  .ftr-meta {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 14px;
    font-size: 12px;
    color: var(--fg-muted);
  }}
  footer a.ftr-link {{
    color: var(--fg);
    text-decoration: none;
    border-bottom: 1px solid var(--hairline-input);
    font-weight: 500;
  }}
  footer a.ftr-link:hover {{
    color: var(--accent);
    border-bottom-color: var(--accent);
  }}

  /* Responsive Breakpoints */
  @media (max-width: 1024px) {{
    .kpi-strip {{
      grid-template-columns: repeat(2, minmax(0, 1fr));
      padding-block: 10px;
    }}
    .kpi-cell {{
      padding: 14px 16px;
      border-inline-start: none;
      border-top: 1px solid var(--hairline);
    }}
    .kpi-cell:nth-child(1),
    .kpi-cell:nth-child(2) {{
      border-top: none;
    }}
    .kpi-cell:nth-child(even) {{
      border-inline-start: 1px solid var(--hairline);
    }}
    .stage-body {{
      grid-template-columns: 1fr;
    }}
    .pillar-strip {{
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }}
    .pillar-cell {{
      border-top: 1px solid var(--hairline-soft);
    }}
    .pillar-cell:nth-child(3n+1) {{
      border-inline-start: none;
    }}
    .decision-panel,
    .bottom-split {{
      grid-template-columns: 1fr;
      gap: 28px;
    }}
  }}

  @media (max-width: 639px) {{
    #site-header {{
      padding: 12px 12px 0;
    }}
    #site-header-inner {{
      height: 54px;
      padding-inline: 14px;
    }}
    #site-header[data-scrolled="true"] #site-header-inner {{
      max-width: calc(100% - 8px);
      height: 46px;
      padding-inline: 12px;
    }}
    .nav-tag {{ display: none; }}
    .nav-cta-text {{ display: none; }}
    main {{
      padding: 88px 16px 40px;
    }}
    h1 {{
      font-size: 28px;
    }}
    h2.display-h2 {{
      font-size: 23px;
    }}
    .kpi-strip {{
      grid-template-columns: 1fr;
    }}
    .kpi-cell {{
      padding: 12px 0;
      border-inline-start: none !important;
      border-top: 1px solid var(--hairline);
    }}
    .kpi-cell:first-child {{
      border-top: none;
    }}
    .pillar-strip {{
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }}
    .pillar-cell:nth-child(3n+1) {{
      border-inline-start: 1px solid var(--hairline-soft);
    }}
    .pillar-cell:nth-child(odd) {{
      border-inline-start: none;
    }}
    .scale-grid {{
      grid-template-columns: 1fr;
    }}
    .stage-toolbar {{
      padding: 10px 12px;
      gap: 8px;
    }}
    .stage-body {{
      padding: 14px 12px;
      gap: 16px;
    }}
    [data-slot="segmented-control"] {{
      max-width: 100%;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }}
    .seg-btn {{
      padding: 5px 10px;
      font-size: 11.5px;
    }}
    .seg-btn.sm {{
      padding: 4px 9px;
      font-size: 11px;
    }}
    .sens-cell {{
      padding: 8px 6px;
    }}
    .inspector-total {{
      white-space: normal;
      overflow-wrap: anywhere;
    }}
  }}

  /* Spotless Light Paper Print Stylesheet */
  @media print {{
    @page {{ size: A4; margin: 12mm; }}
    :root, html.dark {{
      color-scheme: light !important;
      --bg: #FFFFFF !important;
      --surface: #FFFFFF !important;
      --stage: #FFFFFF !important;
      --well: #FAF8F5 !important;
      --surface-low: #F3EFEA !important;
      --fg: #1C1917 !important;
      --fg-muted: #57534E !important;
      --primary: #C45C3A !important;
      --accent: #C45C3A !important;
      --success-ink: #15803D !important;
      --hairline: #E7E2DA !important;
      --hairline-soft: #E7E2DA !important;
      --stage-shadow: none !important;
      --horizon-glow: none !important;
      --ca-accent-deep: #6D2B07 !important;
      --ca-accent-mid: #A94A10 !important;
      --ca-accent-base: #C45C3A !important;
      --ca-accent-light: #E88238 !important;
      --ca-ribbon-start: #29231F !important;
      --ca-ribbon-end: #14110F !important;
      --ca-shadow-col: #000000 !important;
    }}
    *, *::before, *::after {{
      -webkit-print-color-adjust: exact !important;
      print-color-adjust: exact !important;
      transition: none !important;
      animation: none !important;
    }}
    html, body {{
      background: #FFFFFF !important;
      color: #1C1917 !important;
      font-size: 11px;
    }}
    #site-header, .no-print {{ display: none !important; }}
    .peel-note:not(.active) {{ display: none !important; }}
    .pillar-cell-name {{
      white-space: normal !important;
      overflow: visible !important;
      text-overflow: clip !important;
    }}
    details.ca-accordion > summary .acc-chev,
    details.sub-drawer > summary .acc-chev {{ display: none !important; }}
    main {{ padding: 0 !important; }}
    .stage-bezel {{ padding: 0 !important; background: transparent !important; box-shadow: none !important; }}
    .stage-card {{ border: 1px solid #E7E2DA !important; box-shadow: none !important; }}
    .stage-body {{
      display: block !important;
      padding: 16px !important;
    }}
    .diagram-well {{
      break-inside: avoid !important;
      page-break-inside: avoid !important;
      margin-bottom: 14px !important;
    }}
    .donut-col {{
      position: static !important;
      display: flex !important;
      flex-direction: column !important;
      align-items: center !important;
      justify-content: center !important;
      break-inside: avoid !important;
      page-break-inside: avoid !important;
      margin: 10px 0 18px !important;
      clear: both !important;
    }}
    .inspector-col {{
      display: flex !important;
      flex-direction: column !important;
      margin-top: 8px !important;
      break-inside: avoid !important;
      page-break-inside: avoid !important;
    }}
    .table-wrap {{
      overflow: visible !important;
      padding-bottom: 4px !important;
    }}
    table {{
      width: 100% !important;
      table-layout: auto !important;
      font-size: 9.5px !important;
    }}
    th, td {{
      padding: 5px 5px !important;
    }}
    th {{
      white-space: normal !important;
      font-size: 9.5px !important;
      line-height: 1.25 !important;
    }}
    .range-pill {{
      white-space: normal !important;
      padding: 1px 5px !important;
      font-size: 9px !important;
    }}
    .eq-scroll {{ max-height: none !important; overflow: visible !important; }}
    input.num-in {{
      border: none !important;
      background: transparent !important;
      padding: 0 !important;
      height: auto !important;
      field-sizing: content;
      width: auto !important;
      min-width: 3ch !important;
      max-width: 100% !important;
      font-size: 9.5px !important;
      text-align: end !important;
      color: #1C1917 !important;
    }}
    input.num-in.xs {{
      min-width: 2.5ch !important;
      max-width: 6ch !important;
    }}
    tr, .step-row {{ break-inside: avoid; page-break-inside: avoid; }}
    footer {{ padding: 12px 0 0; border-top: 1px solid #E7E2DA; }}
  }}

  @media (prefers-reduced-motion: reduce) {{
    * {{ transition-duration: 0.01ms !important; }}
  }}
</style>
</head>
<body>
<div class="page-wrap">

  <!-- Morphing Floating Glass Topbar -->
  <header id="site-header" data-scrolled="false">
    <div id="site-header-inner">
      <div class="nav-brand">
        {LOGO_SVG_HEADER}
        <span class="nav-wordmark">CostAnatomy</span>
        <span class="nav-tag" id="lbl-brand-tag"></span>
      </div>
      <div class="nav-actions">
        <button type="button" id="lang-toggle-btn" class="nav-util-btn" aria-label="Switch language" title="Switch language">
          {_IC_TRANSLATE}
          <span id="lang-toggle-label">{initial_lang_btn_label}</span>
        </button>
        <button type="button" id="theme-toggle-btn" class="nav-util-btn icon-only" aria-label="Toggle light or dark mode" title="Toggle light or dark mode" aria-pressed="true">
          <span id="theme-toggle-icon">{_IC_SUN}</span>
        </button>
        <button type="button" id="btn-reset" class="nav-util-btn icon-only" aria-label="Reset inputs" title="Reset inputs">
          {_IC_RESET}
        </button>
        <button type="button" id="btn-print" class="nav-cta-btn">
          {_IC_PRINT}
          <span class="nav-cta-text" id="lbl-print-pdf"></span>
        </button>
      </div>
    </div>
  </header>

  <main>
    <div class="container">

      <!-- Editorial Horizon Header + Open Hairline 4-KPI Strip -->
      <section class="hero-section">
        <div style="display:flex;flex-direction:column;gap:12px;">
          <p class="hero-kicker mono" id="hero-kicker"></p>
          <h1 id="hdr-title" dir="auto">{title_clean}</h1>
        </div>
        <div class="meta-strip" id="hdr-meta"></div>
        <div class="spec-stripe" id="hdr-spec" dir="auto" style="display:none"></div>
        <div class="kpi-strip" id="summary-cards"></div>
      </section>

      <!-- Top-Lit Specular Dissection Stage -->
      <section id="visual-specimen-plate">
        <div class="stage-bezel">
          <div class="stage-card">
            <div class="stage-toolbar no-print">
              <div id="diag-tablist" role="tablist" data-slot="segmented-control" aria-label="Dissection view">
                <span id="diag-tab-indicator" class="seg-indicator" aria-hidden="true"></span>
                <button type="button" role="tab" id="btn-viz-2d" data-viz-mode="2d" aria-selected="true" class="seg-btn active"></button>
                <button type="button" role="tab" id="btn-viz-3d" data-viz-mode="3d" aria-selected="false" class="seg-btn"></button>
              </div>
              <button type="button" id="btn-peel-margin" class="peel-btn" aria-pressed="false" style="display:none">
                {_IC_PEEL}
                <span id="peel-label"></span>
              </button>
            </div>

            <div class="stage-body">
              <div id="diagram-well" class="diagram-well" dir="ltr"></div>
              <div class="donut-col">
                <div id="donut-well" class="donut-well" dir="ltr"></div>
                <span id="peel-status-note" class="peel-note mono"></span>
              </div>
              <div class="inspector-col">
                <div class="inspector-head">
                  <span id="inspector-title" class="inspector-title"></span>
                  <span id="inspector-total" class="inspector-total mono"></span>
                </div>
                <div id="inspector-items" class="inspector-items"></div>
              </div>
            </div>

            <div id="pillar-cards" class="pillar-strip" style="display:none"></div>
          </div>
        </div>
      </section>

      <!-- Open Hairline 2-Column Decision Panel -->
      <section id="decision-panel" class="decision-panel" style="display:none"></section>

      <!-- Interactive First-Principles Rate Ledger -->
      <section class="ledger-section">
        <div class="ledger-head">
          <div>
            <h2 class="display-h2" id="sec1-title"></h2>
            <p class="ledger-sub" id="sec1-sub"></p>
          </div>
          <div class="ledger-controls no-print">
            <div id="site-preset-group" role="tablist" data-slot="segmented-control" aria-label="Site Burden Preset" style="display:none">
              <span id="burden-tab-indicator" class="seg-indicator" aria-hidden="true"></span>
              <button type="button" role="tab" id="btn-site-remote" data-site-preset="remote" class="seg-btn sm active"></button>
              <button type="button" role="tab" id="btn-site-incity" data-site-preset="incity" class="seg-btn sm"></button>
              <button type="button" role="tab" id="btn-site-urban" data-site-preset="urban" class="seg-btn sm"></button>
            </div>
            <div id="range-tablist" role="tablist" data-slot="segmented-control" aria-label="Market Range Mode">
              <span id="range-tab-indicator" class="seg-indicator" aria-hidden="true"></span>
              <button type="button" role="tab" id="btn-rng-low" data-range-btn="low" class="seg-btn sm"></button>
              <button type="button" role="tab" id="btn-rng-mean" data-range-btn="mean" class="seg-btn sm active"></button>
              <button type="button" role="tab" id="btn-rng-high" data-range-btn="high" class="seg-btn sm"></button>
            </div>
          </div>
        </div>
        <div id="tables-container" class="ledger-accordions"></div>
      </section>

      <!-- Bottom 12-Col Split: Sequential Equations + Audit Gate / Sensitivity / Sources -->
      <section class="bottom-split">
        <div class="bottom-col">
          <button type="button" id="eq-toggle-btn" class="eq-toggle-btn" aria-expanded="true">
            <h2 class="section-h2-sm" id="sec2-title"></h2>
            <span id="eq-chevron">{_IC_CHEV}</span>
          </button>
          <div id="steps-container" class="eq-scroll"></div>
        </div>

        <div class="bottom-col" id="right-audit-col"></div>
      </section>

    </div>
  </main>

  <!-- Quiet Editorial Footer -->
  <footer>
    <div class="footer-inner">
      <div class="ftr-brand-wrap">
        {LOGO_SVG_FOOTER}
        <span class="nav-wordmark" style="font-size:14px;">CostAnatomy</span>
      </div>
      <div class="ftr-meta">
        <span id="ftr-attr">{_clean_text(ftr_prefix_ar if is_rtl else ftr_prefix_en)}<a class="ftr-link" dir="ltr" href="{website_url_clean}" target="_blank" rel="noopener noreferrer">{website_host_clean}</a></span>
        <span id="ftr-note">{_clean_text(ftr_note_ar if is_rtl else ftr_note_en)}</span>
        <span id="ftr-aace" class="mono" dir="ltr"></span>
      </div>
    </div>
  </footer>
</div>

<script id="costanatomy-runtime">
const BASE_DATA = {safe_json};
let state = JSON.parse(JSON.stringify(BASE_DATA));
let uiLang = (BASE_DATA.project && BASE_DATA.project.is_rtl) ? 'ar' : 'en';
let rangeMode = 'mean';
let sitePreset = 'remote';
let isDarkTheme = true;
let vizMode = '2d';
let activeLayerIdx = 1;
let peelMarginActive = false;
let eqOpen = true;
const ledgerOpenState = {{ mat: true, crew: false, burden: false, equip: false, levies: false }};
const drawerOpenState = {{ auditChecks: false, sensAll: false, srcAll: false }};

const PILLAR_DEFS = {_PILLAR_DEFS_JS};

const SUN_SVG = {_safe_embed_json(_IC_SUN)};
const MOON_SVG = {_safe_embed_json(_IC_MOON)};
const CHEV_SVG = {_safe_embed_json(_IC_CHEV)};

const I18N = {{
  ar: {{
    brandTag: 'تحليل السعر من المبادئ الهندسية',
    printPdf: 'طباعة PDF',
    kickerPrefix: 'تقرير تفاعلي أوفلاين',
    gatePass: 'اجتاز التدقيق',
    gateReview: 'يتطلب مراجعة',
    switchLang: 'تبديل اللغة',
    toggleTheme: 'تبديل الوضع الليلي والنهاري',
    reset: 'إعادة ضبط المدخلات',
    role: 'الدور:',
    location: 'الموقع:',
    date: 'التاريخ:',
    boqQty: 'كمية المقايسة:',
    netBoq: 'التكلفة المباشرة الصافية / وحدة',
    netBoqSub: 'لا يشمل مصاريف المقاول الرئيسي والضريبة المستردة',
    netEng: 'التكلفة المباشرة للوحدة الهندسية',
    totalProj: 'إجمالي التكلفة المباشرة',
    envelopeLbl: 'النطاق السوقي:',
    recVat: 'ضريبة القيمة المضافة المستردة (معزولة)',
    cashOutlay: 'إجمالي التدفق النقدي:',
    noRecVat: 'بدون ضريبة قيمة مضافة مستردة',
    inhouseKpi: 'وفر التنفيذ المباشر',
    inhouseKpiPrem: 'فارق التنفيذ المباشر',
    marginsKpi: 'هوامش الموردين والباطن المضمنة',
    viz2d: 'مقطع معماري 2D',
    viz3d: 'مجسم تفصيلي 3D',
    peelOff: 'فصل هامش مقاول الباطن',
    peelOn: 'تم فصل هامش الباطن',
    peelNoteOff: 'اضغط على أي قطاع للتفاصيل',
    peelNoteOn: 'تم فصل هامش الباطن',
    execTitle: 'مقارنة أسلوب التنفيذ',
    execInsLbl: 'تأمينات العمالة الدائمة',
    execSubLbl: 'مقاول باطن متخصص',
    execInhLbl: 'تنفيذ ذاتي مباشر',
    execSavLbl: 'صافي الوفر للوحدة',
    execPremLbl: 'زيادة التنفيذ الذاتي',
    bpTitle: 'نقاط اقتصاديات الحجم',
    bpSmall: 'صغير 25%',
    bpBase: 'أساسي 100%',
    bpLarge: 'كبير 250%',
    sec1Title: 'دفتر مدخلات السعر الأولية',
    sec1Sub: 'عدّل أي بند أو غيّر بدائل أعباء الموقع والنطاق السوقي لإعادة حساب المؤشرات فوراً بدون أي فرق حسابي.',
    siteRemote: 'نائي',
    siteInCity: 'داخل المدينة',
    siteUrban: 'كثافة حضرية',
    rngLow: 'أدنى',
    rngMean: 'متوسط',
    rngHigh: 'أقصى',
    tblMat: 'الخامات الأساسية وإكسسوارات التثبيت والمستهلكات',
    tblCrew: 'طواقم العمالة وساعات الإنتاج الصافية بالموقع',
    tblBurden: 'أعباء الموقع والسكن والمواصلات والسهرات',
    tblEquip: 'المعدات والشدات والنقل والاختبارات',
    tblLevies: 'الأعباء النظامية وهامش مقاول الباطن',
    colItem: 'البند / المدخل الأولي',
    colUnit: 'الوحدة',
    colRange: 'نطاق السوق',
    colQty: 'الكمية الصافية',
    colWaste: 'معامل الهالك',
    colRate: 'السعر الصافي المعتمد',
    colCost: 'التكلفة',
    colRole: 'الطاقم / المهنة',
    colCount: 'العدد',
    colWage: 'الأجر اليومي',
    colDailyCost: 'تكلفة اليومية',
    colOutput: 'الإنتاجية / اليوم',
    colBasis: 'الأساس الهندسي',
    colFactor: 'المعامل / الحمولة / المرات',
    colExtras: 'مرافق / تعتيق / وجبة',
    colPct: 'النسبة %',
    fixedTariff: 'سعر موحد',
    reusesLbl: 'مرات استخدام',
    payloadLbl: 'حمولة النقلة',
    unloadLbl: 'تعتيق النقلة',
    netHrsLbl: 'ساعة إنتاج صافية من',
    workersLbl: 'أفراد مشتركين',
    daysLbl: 'يوم عمل',
    occLbl: 'نسبة السهرة',
    otHrsLbl: 'ساعات سهرة',
    mealLbl: 'وجبة السهرة',
    convStepHdr: 'التحويل لوحدة المقايسة وإجمالي الكمية',
    lotLbl: 'مقطوعية موزعة على الكمية',
    sec2Title: 'معادلات الحساب المتسلسلة (فرق 0.00)',
    gaugeTitle: 'النطاق السوقي وبوابة التدقيق',
    auditPassBadge: 'اجتاز التدقيق',
    auditReviewBadge: 'يتطلب مراجعة',
    auditChecksToggle: 'فحوصات التدقيق الهندسي',
    sensTitle: 'حساسية أسعار الخامات (-10% / +10% / +20%)',
    sensAllToggle: 'عرض جميع محركات الحساسية',
    sensMatLbl: 'خامات',
    srcTitle: 'سجل مصادر الأسعار الموثقة',
    srcAllToggle: 'عرض جميع المصادر الموثقة',
    pass: 'مطابق',
    review: 'مراجعة',
    driver: 'المحرك السعري',
    srcItem: 'البند / المدخل',
    srcConf: 'الموثوقية',
    srcDate: 'التاريخ',
    srcUrl: 'المصدر المرجعي',
    ftrAttrPrefix: {_safe_embed_json(ftr_prefix_ar)},
    ftrNote: {_safe_embed_json(ftr_note_ar)},
  }},
  en: {{
    brandTag: 'First-Principles Rate Build-Up',
    printPdf: 'Print PDF',
    kickerPrefix: 'OFFLINE INTERACTIVE REPORT',
    gatePass: 'Audit Pass',
    gateReview: 'Audit Review',
    switchLang: 'Switch language',
    toggleTheme: 'Toggle light or dark mode',
    reset: 'Reset inputs',
    role: 'Role:',
    location: 'Location:',
    date: 'Date:',
    boqQty: 'BOQ Quantity:',
    netBoq: 'Net Direct Cost / BOQ Unit',
    netBoqSub: 'Excludes Asker OH&P & recoverable VAT',
    netEng: 'Net Direct Cost / Engineering Unit',
    totalProj: 'Total Project Direct Cost',
    envelopeLbl: 'Envelope:',
    recVat: 'Recoverable VAT (Isolated)',
    cashOutlay: 'Gross Cash Outlay:',
    noRecVat: 'Zero recoverable VAT isolated',
    inhouseKpi: 'In-House Direct Saving',
    inhouseKpiPrem: 'In-House Cost Variance',
    marginsKpi: 'Embedded Upstream Margins',
    viz2d: '2D Architectural Section',
    viz3d: '3D Isometric Cutaway',
    peelOff: 'Peel Subcon Margin',
    peelOn: 'Subcon Margin Peeled',
    peelNoteOff: 'Click ring or pillar to inspect',
    peelNoteOn: 'P6 Peeled',
    execTitle: 'Execution Method Comparison',
    execInsLbl: 'Permanent Payroll Ins.',
    execSubLbl: 'Specialist Subcontractor',
    execInhLbl: 'In-House Direct Labor',
    execSavLbl: 'Net Unit Saving',
    execPremLbl: 'Net In-House Premium',
    bpTitle: 'Economies of Scale Breakpoints',
    bpSmall: 'Small 25%',
    bpBase: 'Base 100%',
    bpLarge: 'Large 250%',
    sec1Title: 'First-Principles Rate Ledger',
    sec1Sub: 'Edit any rate or switch site burden and market presets to recalculate all KPIs with zero arithmetic variance.',
    siteRemote: 'Remote',
    siteInCity: 'In-City',
    siteUrban: 'Urban',
    rngLow: 'Min',
    rngMean: 'Mean',
    rngHigh: 'Max',
    tblMat: 'Primary Materials, Fixings & Consumables',
    tblCrew: 'Site Installation Crews & Productivity',
    tblBurden: 'Site Burden, Housing, Transport & Overtime',
    tblEquip: 'Equipment, Formwork Reuses, Freight & QC',
    tblLevies: 'Statutory Levies & Subcontractor Margin',
    colItem: 'Primary Input',
    colUnit: 'Unit',
    colRange: 'Market Range',
    colQty: 'Net Qty',
    colWaste: 'Waste Mult',
    colRate: 'Approved Net Rate',
    colCost: 'Unit Cost',
    colRole: 'Crew / Trade Role',
    colCount: 'Count',
    colWage: 'Daily Wage',
    colDailyCost: 'Daily Cost',
    colOutput: 'Daily Output',
    colBasis: 'Engineering Basis',
    colFactor: 'Payload / Reuses / Output',
    colExtras: 'Extras / Unload / Meal',
    colPct: 'Rate %',
    fixedTariff: 'Single rate',
    reusesLbl: 'reuses',
    payloadLbl: 'payload/trip',
    unloadLbl: 'unloading/trip',
    netHrsLbl: 'net hrs of',
    workersLbl: 'workers shared',
    daysLbl: 'workdays',
    occLbl: 'night share',
    otHrsLbl: 'OT hrs',
    mealLbl: 'evening meal',
    convStepHdr: 'BOQ Unit Conversion & Full Quantity Total',
    lotLbl: 'Amortized across BOQ qty',
    sec2Title: 'Sequential Calculation Equations (0.00 Variance)',
    gaugeTitle: 'Market Range & Audit Gate',
    auditPassBadge: 'AUDIT PASS',
    auditReviewBadge: 'AUDIT REVIEW',
    auditChecksToggle: 'Verification Checks',
    sensTitle: 'Material Price Sensitivity (-10% / +10% / +20%)',
    sensAllToggle: 'All Sensitivity Drivers',
    sensMatLbl: 'Mat.',
    srcTitle: 'Verified Price Sources Register',
    srcAllToggle: 'All Verified Sources',
    pass: 'PASS',
    review: 'REVIEW',
    driver: 'Cost Driver',
    srcItem: 'Stage / Input',
    srcConf: 'Confidence',
    srcDate: 'Date',
    srcUrl: 'Reference Source',
    ftrAttrPrefix: {_safe_embed_json(ftr_prefix_en)},
    ftrNote: {_safe_embed_json(ftr_note_en)},
  }},
}};

const DEC_DIGITS = 32;
const DEC_SCALE = 10n ** BigInt(DEC_DIGITS);
const CURRENCY_DECIMALS = {_CURRENCY_DECIMALS_JS};
const AACE_BANDS = {_AACE_BANDS_JS};

function getCurDec(proj) {{
  if (proj && proj.currency_decimals != null && Number.isFinite(Number(proj.currency_decimals))) {{
    return Math.max(0, Math.min(4, Math.trunc(Number(proj.currency_decimals))));
  }}
  const code = String((proj && proj.target_currency) || '').trim().toUpperCase();
  return CURRENCY_DECIMALS[code] != null ? CURRENCY_DECIMALS[code] : 2;
}}

function getCalcDec(proj) {{
  if (proj && proj.calc_decimals != null && Number.isFinite(Number(proj.calc_decimals))) {{
    return Math.max(0, Math.min(6, Math.trunc(Number(proj.calc_decimals))));
  }}
  return getCurDec(proj);
}}

function safeHttpUrl(raw) {{
  const s = String(raw == null ? '' : raw).trim();
  if (!/^https:\\/\\/[^\\s"'<>`\\x00-\\x1f\\x7f]+$/i.test(s)) return '';
  return s;
}}

function escHtml(str) {{
  return String(str == null ? '' : str)
    .replace(/\\u2014/g, '-')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}}

function toScaled(val) {{
  if (typeof val === 'bigint') return val;
  if (val == null) return 0n;
  let s = typeof val === 'string' ? val.trim() : String(Number(val));
  if (!s || s === 'NaN' || s === 'Infinity' || s === '-Infinity') return 0n;
  let sign = 1n;
  if (s[0] === '-') {{ sign = -1n; s = s.slice(1); }}
  else if (s[0] === '+') {{ s = s.slice(1); }}
  let exp = 0;
  const eIdx = s.search(/[eE]/);
  if (eIdx !== -1) {{
    exp = parseInt(s.slice(eIdx + 1), 10);
    s = s.slice(0, eIdx);
  }}
  const dot = s.indexOf('.');
  let digits = s;
  let fracLen = 0;
  if (dot !== -1) {{
    digits = s.slice(0, dot) + s.slice(dot + 1);
    fracLen = s.length - dot - 1;
  }}
  if (!/^[0-9]+$/.test(digits)) return 0n;
  digits = digits.replace(/^0+/, '') || '0';
  const shift = DEC_DIGITS + exp - fracLen;
  let bi = BigInt(digits);
  if (shift >= 0) {{
    bi *= (10n ** BigInt(shift));
  }} else {{
    const div = 10n ** BigInt(-shift);
    bi = (bi + div / 2n) / div;
  }}
  return sign * bi;
}}

function mulScaled(...vals) {{
  if (vals.length === 0) return DEC_SCALE;
  let prod = 1n;
  for (const v of vals) {{
    prod *= toScaled(v);
  }}
  if (vals.length === 1) return prod;
  const scaleDiv = DEC_SCALE ** BigInt(vals.length - 1);
  const sign = prod < 0n ? -1n : 1n;
  const absP = prod < 0n ? -prod : prod;
  return sign * ((absP + scaleDiv / 2n) / scaleDiv);
}}

function divScaled(numVal, denVal) {{
  const n = toScaled(numVal);
  const d = toScaled(denVal);
  if (d === 0n) return 0n;
  const sign = (n < 0n) !== (d < 0n) ? -1n : 1n;
  const absN = n < 0n ? -n : n;
  const absD = d < 0n ? -d : d;
  return sign * ((absN * DEC_SCALE + absD / 2n) / absD);
}}

function roundDecScaled(sc, dec) {{
  if (sc === 0n) return 0n;
  const d = Math.max(0, Math.min(12, Math.trunc(Number(dec != null ? dec : 2))));
  const div = 10n ** BigInt(DEC_DIGITS - d);
  const half = div / 2n;
  const sign = sc < 0n ? -1n : 1n;
  const abs = sc < 0n ? -sc : sc;
  const units = (abs + half) / div;
  return sign * units * div;
}}

function scaledToNumDec(sc, dec) {{
  const d = Math.max(0, Math.min(12, Math.trunc(Number(dec != null ? dec : 2))));
  const div = 10n ** BigInt(DEC_DIGITS - d);
  const units = roundDecScaled(sc, d) / div;
  return Number(units) / (10 ** d);
}}

function round2Scaled(sc, dec) {{
  const d = dec != null ? dec : getCalcDec(typeof state !== 'undefined' ? state.project : null);
  return roundDecScaled(sc, d);
}}

function scaledToNum2(sc, dec) {{
  const d = dec != null ? dec : getCalcDec(typeof state !== 'undefined' ? state.project : null);
  return scaledToNumDec(sc, d);
}}

function round2(val, dec) {{
  const d = dec != null ? dec : getCalcDec(typeof state !== 'undefined' ? state.project : null);
  if (typeof val === 'bigint') return scaledToNumDec(val, d);
  if (typeof val === 'number' && (!Number.isFinite(val) || val === 0)) return 0;
  return scaledToNumDec(toScaled(val), d);
}}

function scaledToDecStr(sc) {{
  if (sc === 0n) return '0';
  const sign = sc < 0n ? '-' : '';
  const abs = sc < 0n ? -sc : sc;
  const intPart = abs / DEC_SCALE;
  const fracPart = String(abs % DEC_SCALE).padStart(DEC_DIGITS, '0').replace(/0+$/, '');
  return fracPart ? `${{sign}}${{intPart}}.${{fracPart}}` : `${{sign}}${{intPart}}`;
}}

const AR_CURRENCIES = {_AR_CURRENCIES_JS};
const UNIT_MAP_AR = {_UNIT_MAP_AR_JS};
const UNIT_MAP_EN = {_UNIT_MAP_EN_JS};

const RLM = '\\u200f';

function q12Div(numVal, denVal) {{
  return scaledToNumDec(divScaled(numVal, denVal), 12);
}}

function sanitizeRtlText(str) {{
  let out = String(str == null ? '' : str).replace(/\\u2014/g, '-');
  out = out
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])مم3(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'مم³')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])سم3(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'سم³')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])مم2(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'مم²')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])سم2(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'سم²')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])م3(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'م³')
    .replace(/(?<![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])م2(?![A-Za-z0-9_\\u0621-\\u064A\\u0660-\\u0669])/g, 'م²');
  out = out.replace(/([0-9A-Za-z%])\\s*\\/\\s*([\\u0600-\\u06FF])/g, '$1 لكل $2');
  return out;
}}

function wrapRtlMath(formula) {{
  const clean = String(formula == null ? '' : formula).trim();
  if (!clean) return '';
  const guarded = clean.replace(/([\\[\\(\\]\\)]|[+\\-×÷=])/g, `${{RLM}}$1${{RLM}}`);
  return `${{RLM}}${{guarded}}${{RLM}}`;
}}

function fmtCurrency(cur, lang) {{
  const code = String(cur || '').trim().toUpperCase();
  if (!code || code === '-') return '-';
  if (lang === 'ar') return AR_CURRENCIES[code] || code;
  return code;
}}

function fmtUnit(u, lang) {{
  const raw = String(u || '').trim();
  if (!raw) return '';
  if (raw.includes('/')) {{
    const parts = raw.split('/').map((x) => x.trim()).filter(Boolean);
    if (parts.length === 2) {{
      const lhs = fmtUnit(parts[0], lang);
      const rhs = fmtUnit(parts[1], lang);
      return lang === 'ar' ? `${{lhs}} لكل ${{rhs}}` : `${{lhs}}/${{rhs}}`;
    }}
  }}
  const key = raw.toLowerCase();
  if (lang === 'ar') {{
    return UNIT_MAP_AR[key] || UNIT_MAP_AR[raw] || sanitizeRtlText(raw);
  }}
  return UNIT_MAP_EN[key] || UNIT_MAP_EN[raw] || raw;
}}

function fmtRateUnit(cur, u, lang) {{
  const cLbl = fmtCurrency(cur, lang);
  const uLbl = fmtUnit(u, lang);
  if (!uLbl) return cLbl;
  return lang === 'ar' ? `${{cLbl}} لكل ${{uLbl}}` : `${{cLbl}}/${{uLbl}}`;
}}

function fmtInputRate(n) {{
  const v = Number(n || 0);
  if (!Number.isFinite(v) || v === 0) return '0';
  const curDec = getCurDec(typeof state !== 'undefined' ? state.project : null);
  const factor = 10 ** curDec;
  const rCur = Math.round(v * factor) / factor;
  if (Math.abs(v - rCur) < 5e-5) {{
    return curDec === 0 ? String(Math.round(rCur)) : rCur.toFixed(curDec).replace(/\\.?0+$/, '');
  }}
  const digs = Math.abs(v) < 0.01 ? 6 : 4;
  return v.toFixed(digs).replace(/\\.?0+$/, '');
}}

function fmt(n, decOverride) {{
  const d = decOverride != null ? decOverride : getCurDec(typeof state !== 'undefined' ? state.project : null);
  const v = Number(n || 0);
  const safe = Number.isFinite(v) ? v : 0;
  return safe.toLocaleString('en-US', {{ minimumFractionDigits: d, maximumFractionDigits: d }});
}}

function fmtFlex(n) {{
  const v = Number(n || 0);
  if (!Number.isFinite(v)) return '0';
  if (Math.abs(v - Math.round(v)) < 1e-9) return Math.round(v).toLocaleString('en-US');
  return v.toLocaleString('en-US', {{ minimumFractionDigits: 0, maximumFractionDigits: 4 }});
}}

function fmtLossLabels(c) {{
  if (Math.abs(Number(c.loss_multiplier || 1) - 1) <= 1e-9) return {{ ar: '', en: '' }};
  const lb = c.loss_breakdown;
  if (Array.isArray(lb) && lb.length > 0) {{
    const pAr = [];
    const pEn = [];
    lb.forEach((it) => {{
      const pv = Number(it && it.pct ? it.pct : 0);
      if (pv <= 0) return;
      const pTxt = fmtFlex(pv * 100);
      const rsn = String(it.reason || '').trim();
      pAr.push(rsn ? `${{pTxt}}% ${{sanitizeRtlText(rsn)}}` : `${{pTxt}}%`);
      pEn.push(rsn ? `${{pTxt}}% ${{rsn}}` : `${{pTxt}}%`);
    }});
    if (pAr.length > 0) {{
      return {{ ar: ` × معامل الهالك (${{pAr.join(' + ')}})`, en: ` × Waste Mult (${{pEn.join(' + ')}})` }};
    }}
  }}
  return {{ ar: ' × معامل الهالك', en: ' × Waste Mult' }};
}}

function classifyAaceScaled(confTotalsSc, totalNetSc) {{
  if (totalNetSc <= 0n) return 'Class 5';
  const v = confTotalsSc.verified_quote || 0n;
  const o = confTotalsSc.official_index || 0n;
  const b = confTotalsSc.benchmark || 0n;
  const a = confTotalsSc.assumed || 0n;
  if (v * 100n >= totalNetSc * 70n && a * 100n <= totalNetSc * 5n) return 'Class 1';
  if ((v + o) * 100n >= totalNetSc * 65n && a * 100n <= totalNetSc * 15n) return 'Class 2';
  if ((v + o + b) * 100n >= totalNetSc * 75n && a * 100n <= totalNetSc * 25n) return 'Class 3';
  if (a * 100n <= totalNetSc * 55n) return 'Class 4';
  return 'Class 5';
}}

function syncComponentFromBuildup(c, proj) {{
  const engFactor = Number(proj.engineering_to_boq_factor_exact != null ? proj.engineering_to_boq_factor_exact : (proj.engineering_to_boq_factor || 1));
  const baseQty = Number(proj.analysis_quantity_exact != null ? proj.analysis_quantity_exact : (proj.analysis_quantity || 1));
  const conv = Number(c.conversion_multiplier != null ? c.conversion_multiplier : 1);
  const discSc = toScaled(c.commercial_discount_pct || 0);
  const incTaxSc = toScaled(c.includes_tax_pct || 0);
  const recStripSc = (c.tax_recoverable !== false) ? incTaxSc : 0n;
  const bu = c.buildup;
  const _effUcFromRaw = (rawVal) => {{
    const numSc = mulScaled(rawVal, DEC_SCALE - discSc);
    return Number(scaledToDecStr(divScaled(numSc, DEC_SCALE + recStripSc)));
  }};
  const _clearExact = () => {{
    c._edited = true;
    c.net_qty_per_unit_exact = null;
    c.unit_cost_native_exact = null;
    c.raw_unit_cost_exact = null;
  }};

  if (bu && bu.type === 'crew_productivity') {{
    let dailySum = 0;
    (bu.crew || []).forEach((m) => {{
      const line = Number(m.count || 0) * Number(m.daily_wage_mean || 0);
      m.line_daily_cost = Math.round(line * 10000) / 10000;
      dailySum += m.line_daily_cost;
    }});
    bu.crew_daily_mean = Math.round(dailySum * 10000) / 10000;
    c.unit_cost_native = _effUcFromRaw(bu.crew_daily_mean);
    if (bu.site_hours && !bu.site_factor_explicit) {{
      const pH = Number(bu.site_hours.paid_shift_hours || 8);
      const nH = Number(bu.site_hours.net_productive_hours || 8);
      bu.site_factor_exact = nH > 0 ? q12Div(pH, nH) : 1;
      bu.site_factor = Math.round(bu.site_factor_exact * 10000) / 10000;
    }}
    const sf = bu.site_factor_exact != null ? Number(bu.site_factor_exact) : Number(bu.site_factor || 1);
    const dOut = Number(bu.daily_output || 1);
    const qPerOut = dOut > 0 ? q12Div(sf, dOut) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / baseQty)) * conv;
    _clearExact();
  }} else if (bu && bu.type === 'equipment_productivity') {{
    const eqCnt = Number(bu.equipment_count || 1);
    const rental = Number(bu.daily_rental_mean || 0);
    if (bu.daily_fuel_liters != null && bu.fuel_price_per_liter != null) {{
      bu.daily_fuel_cost = Math.round(Number(bu.daily_fuel_liters) * Number(bu.fuel_price_per_liter) * 10000) / 10000;
    }}
    const fuelOp = Number(bu.daily_fuel_cost || 0) + Number(bu.daily_operator_cost || 0);
    bu.plant_daily_cost = Math.round(eqCnt * (rental + fuelOp) * 10000) / 10000;
    c.unit_cost_native = _effUcFromRaw(bu.plant_daily_cost);
    const sf = bu.site_factor_exact != null ? Number(bu.site_factor_exact) : Number(bu.site_factor || 1);
    const dOut = Number(bu.daily_output || 1);
    const qPerOut = dOut > 0 ? q12Div(sf, dOut) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / baseQty)) * conv;
    _clearExact();
  }} else if (bu && bu.type === 'freight_trip') {{
    const matQf = Number(bu.material_qty_per_output || 0);
    const capF = Number(bu.payload_capacity || 1);
    const tripC = Number(bu.trip_cost_mean || 0);
    const unloadC = Number(bu.unloading_cost_per_trip || 0);
    bu.total_trip_cost = Math.round((tripC + unloadC) * 10000) / 10000;
    c.unit_cost_native = _effUcFromRaw(bu.total_trip_cost);
    const qPerOut = capF > 0 ? q12Div(matQf, capF) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / baseQty)) * conv;
    _clearExact();
  }} else if (bu && bu.type === 'worker_allowance') {{
    const pCost = Number(bu.period_cost_mean || 0);
    const exCost = Number(bu.extra_period_cost || 0);
    const ws = Number(bu.workers_shared || 1);
    const dp = Number(bu.days_per_period || 1);
    bu.total_period_cost = Math.round((pCost + exCost) * 10000) / 10000;
    bu.worker_day_cost = (ws * dp) > 0 ? Math.round((bu.total_period_cost / (ws * dp)) * 10000) / 10000 : 0;
    c.unit_cost_native = _effUcFromRaw(bu.total_period_cost);
    const pmd = Number(bu.paid_man_days_exact != null ? bu.paid_man_days_exact : (bu.paid_man_days || 0));
    const qPerOut = (ws * dp) > 0 ? q12Div(pmd, ws * dp) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / baseQty)) * conv;
    _clearExact();
  }} else if (bu && bu.type === 'overtime_shift') {{
    const wage = Number(bu.crew_daily_wage_mean || 0);
    const stdH = Number(bu.standard_shift_hours || 8);
    const otH = Number(bu.overtime_hours || 0);
    const otM = Number(bu.overtime_multiplier || 1.5);
    const hc = Number(bu.crew_headcount || 0);
    const meal = Number(bu.evening_meal_per_worker || 0);
    const occ = Number(bu.occurrence_share != null ? bu.occurrence_share : 1);
    const dOut = Number(bu.daily_output || 1);
    const rawShift = stdH > 0 ? (occ * (((wage / stdH) * otH * otM) + (hc * meal))) : 0;
    bu.per_shift_ot_cost = Math.round(rawShift * 10000) / 10000;
    c.unit_cost_native = _effUcFromRaw(bu.per_shift_ot_cost);
    const qPerOut = dOut > 0 ? q12Div(1, dOut) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / baseQty)) * conv;
    _clearExact();
  }} else if (bu && bu.type === 'reuses') {{
    const matQ = Number(bu.material_qty_per_use || 0);
    const reusesN = Number(bu.reuses_count || 1);
    const qPerOut = reusesN > 0 ? q12Div(matQ, reusesN) : 0;
    const boqRaw = (c.cost_basis === 'per_unit' && c.basis_unit === 'engineering') ? (qPerOut * engFactor) : qPerOut;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = c.basis_unit === 'engineering' ? qPerOut : (qPerOut / engFactor);
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / baseQty)) * conv;
    c._edited = true;
    c.net_qty_per_unit_exact = null;
  }} else if (c._qty_edited) {{
    const workQ = Number(c._work_qty || 0);
    const hasConvLocal = Math.abs(engFactor - 1) > 1e-9;
    const boqRaw = (c.cost_basis === 'per_unit' && hasConvLocal) ? (workQ * engFactor) : workQ;
    c.raw_quantity_input = boqRaw;
    c.eng_raw_quantity_input = workQ;
    c.net_qty_per_unit = (c.cost_basis === 'per_unit' ? boqRaw : (boqRaw / baseQty)) * conv;
    c._edited = true;
    c.net_qty_per_unit_exact = null;
  }}
}}

function applyRangeScenario(mode) {{
  rangeMode = mode;
  const proj = state.project || {{}};
  (state.stages || []).forEach((st, sIdx) => {{
    (st.components || []).forEach((c, cIdx) => {{
      const baseComp = BASE_DATA.stages[sIdx].components[cIdx];
      const ps = baseComp.price_survey || {{}};
      const bu = c.buildup;
      const baseBu = baseComp.buildup;
      if (bu && bu.type === 'crew_productivity' && baseBu) {{
        (bu.crew || []).forEach((m, mIdx) => {{
          const bm = baseBu.crew[mIdx];
          m.daily_wage_mean = mode === 'low' ? bm.daily_wage_low : (mode === 'high' ? bm.daily_wage_high : bm.daily_wage_mean);
        }});
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'equipment_productivity' && baseBu) {{
        bu.daily_rental_mean = mode === 'low' ? baseBu.daily_rental_low : (mode === 'high' ? baseBu.daily_rental_high : baseBu.daily_rental_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'freight_trip' && baseBu) {{
        bu.trip_cost_mean = mode === 'low' ? baseBu.trip_cost_low : (mode === 'high' ? baseBu.trip_cost_high : baseBu.trip_cost_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'worker_allowance' && baseBu) {{
        bu.period_cost_mean = mode === 'low' ? baseBu.period_cost_low : (mode === 'high' ? baseBu.period_cost_high : baseBu.period_cost_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'overtime_shift' && baseBu) {{
        bu.crew_daily_wage_mean = mode === 'low' ? baseBu.crew_daily_wage_low : (mode === 'high' ? baseBu.crew_daily_wage_high : baseBu.crew_daily_wage_mean);
        syncComponentFromBuildup(c, proj);
      }} else if (ps.low_native_effective != null) {{
        c.unit_cost_native = mode === 'low'
          ? ps.low_native_effective
          : (mode === 'high' ? ps.high_native_effective : baseComp.unit_cost_native);
        c.unit_cost_native_exact = mode === 'mean' ? baseComp.unit_cost_native_exact : null;
        c.raw_unit_cost_exact = mode === 'mean' ? baseComp.raw_unit_cost_exact : null;
        c._edited = mode !== 'mean';
      }}
    }});
  }});
  if (sitePreset !== 'remote') {{
    applySitePreset(sitePreset);
  }}
}}

function _matchesSiteCategory(comp, keywords) {{
  const blob = `${{comp.id || ''}} ${{comp.name || ''}}`.toLowerCase();
  return keywords.some((kw) => blob.includes(kw));
}}

function applySitePreset(preset) {{
  sitePreset = preset;
  const proj = state.project || {{}};
  const housingKws = ['housing', 'accommodation', 'camp', 'lodging', 'سكن', 'مبيت', 'إقامة'];
  const shuttleKws = ['shuttle', 'transport', 'bus', 'microbus', 'commute', 'مواصلات', 'انتقالات', 'ميكروباص', 'باص'];
  const lightKws = ['lighting', 'night', 'floodlight', 'generator', 'إنارة', 'ليلية', 'كشافات', 'مولد'];
  (state.stages || []).forEach((st, sIdx) => {{
    (st.components || []).forEach((c, cIdx) => {{
      const baseComp = BASE_DATA.stages[sIdx].components[cIdx];
      const bu = c.buildup;
      const baseBu = baseComp.buildup;
      if (bu && bu.type === 'worker_allowance' && baseBu) {{
        const ak = String(bu.allowance_kind || '').trim().toLowerCase();
        const isHousing = ak === 'housing' || _matchesSiteCategory(c, housingKws);
        const isShuttle = ak === 'transport' || _matchesSiteCategory(c, shuttleKws);
        const zeroIt = (preset === 'incity' && isHousing) || (preset === 'urban' && (isHousing || isShuttle));
        if (zeroIt) {{
          bu.period_cost_mean = 0;
          bu.extra_period_cost = 0;
        }} else {{
          bu.period_cost_mean = rangeMode === 'low'
            ? baseBu.period_cost_low
            : (rangeMode === 'high' ? baseBu.period_cost_high : baseBu.period_cost_mean);
          bu.extra_period_cost = baseBu.extra_period_cost || 0;
        }}
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'overtime_shift' && baseBu) {{
        if (preset === 'urban') {{
          bu.overtime_hours = 0;
          bu.evening_meal_per_worker = 0;
        }} else {{
          bu.overtime_hours = baseBu.overtime_hours;
          bu.evening_meal_per_worker = baseBu.evening_meal_per_worker || 0;
          bu.occurrence_share = baseBu.occurrence_share != null ? baseBu.occurrence_share : 1;
        }}
        syncComponentFromBuildup(c, proj);
      }} else if (bu && bu.type === 'equipment_productivity' && baseBu && Number(c.pillar || 0) === 5 && _matchesSiteCategory(c, lightKws)) {{
        if (preset === 'urban') {{
          bu.daily_rental_mean = 0;
          bu.daily_fuel_liters = 0;
          bu.daily_fuel_cost = 0;
          bu.daily_operator_cost = 0;
        }} else {{
          bu.daily_rental_mean = rangeMode === 'low'
            ? baseBu.daily_rental_low
            : (rangeMode === 'high' ? baseBu.daily_rental_high : baseBu.daily_rental_mean);
          bu.daily_fuel_liters = baseBu.daily_fuel_liters || 0;
          bu.daily_fuel_cost = baseBu.daily_fuel_cost || 0;
          bu.daily_operator_cost = baseBu.daily_operator_cost || 0;
        }}
        syncComponentFromBuildup(c, proj);
      }}
    }});
  }});
}}

function computeGraphState(curState) {{
  let runningNetSc = 0n;
  let totalRecTaxSc = 0n;
  let totalNonRecTaxSc = 0n;
  let totalEmbRecSc = 0n;
  let totalEmbNonRecSc = 0n;
  let totalMarginsSc = 0n;

  const confTotalsSc = {{
    verified_quote: 0n,
    official_index: 0n,
    benchmark: 0n,
    assumed: 0n,
  }};

  const proj = curState.project || {{}};
  const curDec = getCurDec(proj);
  const calcDec = getCalcDec(proj);
  const rCalc = (sc) => roundDecScaled(sc, calcDec);
  const nCalc = (sc) => scaledToNumDec(sc, calcDec);
  const nCur = (sc) => scaledToNumDec(sc, curDec);
  const baseQty = proj.analysis_quantity_exact != null ? proj.analysis_quantity_exact : (proj.analysis_quantity || 1);
  const liveQty = proj._live_qty != null ? proj._live_qty : baseQty;
  const qtyScaledActive = Number(liveQty) > 0 && Number(liveQty) !== Number(baseQty);
  const engFactorExact = proj.engineering_to_boq_factor_exact != null ? proj.engineering_to_boq_factor_exact : (proj.engineering_to_boq_factor || 1);
  const engFactor = Number(engFactorExact);
  const hasConv = Math.abs(engFactor - 1) > 1e-9;
  const itemUnit = String(proj.item_unit || 'unit');
  const engUnit = String(proj.engineering_unit || itemUnit);
  const workUnit = hasConv ? engUnit : itemUnit;
  const scaleToWorkSc = hasConv ? divScaled(1, engFactorExact) : DEC_SCALE;
  const cur = String(proj.target_currency || '');

  const workRateAr = fmtRateUnit(cur, workUnit, 'ar');
  const workRateEn = fmtRateUnit(cur, workUnit, 'en');
  const boqRateAr = fmtRateUnit(cur, itemUnit, 'ar');
  const boqRateEn = fmtRateUnit(cur, itemUnit, 'en');
  const workUAr = fmtUnit(workUnit, 'ar');
  const workUEn = fmtUnit(workUnit, 'en');
  const itemUAr = fmtUnit(itemUnit, 'ar');
  const itemUEn = fmtUnit(itemUnit, 'en');
  const curAr = fmtCurrency(cur, 'ar');
  const curEn = fmtCurrency(cur, 'en');

  const hasPillars = (curState.stages || []).some((st) =>
    (st.components || []).some((c) => PILLAR_DEFS[Number(c.pillar || 0)] != null)
  );
  const rawEntries = [];
  const totalStageCount = (curState.stages || []).length;
  const stageEmbRecRecords = [];
  const stageExecMeta = [];
  let hasCumRecStageTax = false;
  let hasExplicitZeroCumRecTax = false;

  const computedStages = (curState.stages || []).map((st) => {{
    let stageDirectSc = 0n;
    let stageEmbRecSc = 0n;
    const compCostScMap = Object.create(null);
    const stDefaultPillar = Number(st.pillar || (hasPillars ? 6 : 0));

    const comps = (st.components || []).map((c) => {{
      const qtyExactValid = !c._edited && c.net_qty_per_unit_exact != null && Number(c.net_qty_per_unit_exact) === Number(c.net_qty_per_unit);
      const isLumpWithRaw = c.cost_basis === 'lump_sum_amortized' && c.raw_quantity_input != null;
      const lumpConvVal = c.conversion_multiplier != null ? c.conversion_multiplier : 1;
      let netQtySc;
      if (c.cost_basis === 'lump_sum_amortized') {{
        if (isLumpWithRaw) {{
          netQtySc = divScaled(mulScaled(c.raw_quantity_input, lumpConvVal), liveQty);
        }} else if (!qtyScaledActive && qtyExactValid) {{
          netQtySc = toScaled(c.net_qty_per_unit_exact);
        }} else {{
          netQtySc = divScaled(mulScaled(qtyExactValid ? c.net_qty_per_unit_exact : c.net_qty_per_unit, baseQty), liveQty);
        }}
      }} else {{
        netQtySc = toScaled(qtyExactValid ? c.net_qty_per_unit_exact : c.net_qty_per_unit);
      }}
      const netQtyNum = Number(scaledToDecStr(netQtySc));
      const lossExactValid = c.loss_multiplier_exact != null && Number(c.loss_multiplier_exact) === Number(c.loss_multiplier);
      const lossMultVal = lossExactValid ? c.loss_multiplier_exact : c.loss_multiplier;
      const fxExactValid = c.fx_rate_exact != null && Number(c.fx_rate_exact) === Number(c.fx_rate);
      const fxVal = fxExactValid ? c.fx_rate_exact : c.fx_rate;
      const ucExactValid = !c._edited && c.unit_cost_native_exact != null && Number(c.unit_cost_native_exact) === Number(c.unit_cost_native);
      const ucVal = ucExactValid ? c.unit_cost_native_exact : c.unit_cost_native;
      const grossQtySc = isLumpWithRaw
        ? divScaled(mulScaled(c.raw_quantity_input, lumpConvVal, lossMultVal), liveQty)
        : mulScaled(netQtySc, lossMultVal);

      const incTaxNum = Number(c.includes_tax_pct || 0);
      const useRawSingleDiv = incTaxNum > 0 && c.tax_recoverable !== false && ucExactValid && c.raw_unit_cost_exact != null;
      let costSc;
      if (useRawSingleDiv) {{
        const discSc = toScaled(c.commercial_discount_pct || 0);
        const incSc = toScaled(c.includes_tax_pct);
        const numSc = isLumpWithRaw
          ? mulScaled(c.raw_quantity_input, lumpConvVal, lossMultVal, c.raw_unit_cost_exact, DEC_SCALE - discSc, fxVal)
          : mulScaled(grossQtySc, c.raw_unit_cost_exact, DEC_SCALE - discSc, fxVal);
        const denSc = isLumpWithRaw ? mulScaled(liveQty, DEC_SCALE + incSc) : (DEC_SCALE + incSc);
        costSc = rCalc(divScaled(numSc, denSc));
        const embRec = rCalc(divScaled(mulScaled(numSc, incSc), denSc));
        totalEmbRecSc += embRec;
        stageEmbRecSc += embRec;
      }} else {{
        costSc = isLumpWithRaw
          ? rCalc(divScaled(mulScaled(c.raw_quantity_input, lumpConvVal, lossMultVal, ucVal, fxVal), liveQty))
          : rCalc(mulScaled(grossQtySc, ucVal, fxVal));
        if (incTaxNum > 0) {{
          const incSc = toScaled(c.includes_tax_pct);
          const ucSc = toScaled(ucVal);
          if (c.tax_recoverable !== false) {{
            const embRec = rCalc(mulScaled(grossQtySc, ucSc, incSc, fxVal));
            totalEmbRecSc += embRec;
            stageEmbRecSc += embRec;
          }} else {{
            const discSc = toScaled(c.commercial_discount_pct || 0);
            if (ucExactValid && c.raw_unit_cost_exact != null) {{
              const rawNumSc = mulScaled(grossQtySc, c.raw_unit_cost_exact, DEC_SCALE - discSc, incSc, fxVal);
              totalEmbNonRecSc += rCalc(divScaled(rawNumSc, DEC_SCALE + incSc));
            }} else {{
              const exUcSc = divScaled(ucSc, DEC_SCALE + incSc);
              totalEmbNonRecSc += rCalc(mulScaled(grossQtySc, ucSc - exUcSc, fxVal));
            }}
          }}
        }}
      }}
      stageDirectSc += costSc;

      const cConf = c.confidence || 'assumed';
      confTotalsSc[cConf] = (confTotalsSc[cConf] || 0n) + costSc;

      const costWorkSc = roundDecScaled(mulScaled(costSc, scaleToWorkSc), curDec);
      const costWork = scaledToNumDec(costWorkSc, curDec);
      const bu = c.buildup;
      const cPillar = Number(c.pillar || stDefaultPillar || 0);

      const hasFx = c.currency !== cur && Math.abs(Number(c.fx_rate || 1) - 1) > 1e-9;
      const fxOp = hasFx ? ` × ${{fmtFlex(c.fx_rate)}}` : '';
      const fxLblAr = hasFx ? ' × سعر الصرف' : '';
      const fxLblEn = hasFx ? ' × FX' : '';
      const boqConvOp = (hasConv && c.basis_unit === 'boq') ? ` ÷ ${{fmtFlex(engFactor)}}` : '';
      const boqConvAr = (hasConv && c.basis_unit === 'boq') ? ' ÷ معامل التحويل' : '';
      const boqConvEn = (hasConv && c.basis_unit === 'boq') ? ' ÷ BOQ Factor' : '';
      const cUnitAr = fmtUnit(c.unit, 'ar');
      const cUnitEn = fmtUnit(c.unit, 'en');
      const cCurAr = fmtCurrency(c.currency, 'ar');
      const cCurEn = fmtCurrency(c.currency, 'en');
      const lossLbls = fmtLossLabels(c);

      let formula = '';
      let basisAr = '';
      let basisEn = '';

      if (bu && bu.type === 'crew_productivity') {{
        const terms = (bu.crew || []).map((m) => `(${{fmtFlex(m.count)}} × ${{fmt(m.daily_wage_mean)}})`);
        const sh = bu.site_hours;
        const hasSh = sh && !bu.site_factor_explicit && Math.abs(Number(sh.paid_shift_hours || 8) - Number(sh.net_productive_hours || 8)) > 1e-9;
        const hasSf = Math.abs(Number(bu.site_factor || 1) - 1) > 1e-9;
        let tailOps = '';
        let sfLblAr = '';
        let sfLblEn = '';
        if (hasSh) {{
          const pTxt = fmtFlex(sh.paid_shift_hours);
          const nTxt = fmtFlex(sh.net_productive_hours);
          tailOps += ` × (${{pTxt}} ÷ ${{nTxt}})`;
          const rsnAr = sh.loss_reason ? ` - ${{sanitizeRtlText(sh.loss_reason)}}` : '';
          const rsnEn = sh.loss_reason ? ` - ${{sh.loss_reason}}` : '';
          sfLblAr = ` × معامل ساعات الموقع (${{pTxt}} ÷ ${{nTxt}} ساعة${{rsnAr}})`;
          sfLblEn = ` × Site Hours (${{pTxt}} ÷ ${{nTxt}} hr${{rsnEn}})`;
        }} else if (hasSf) {{
          tailOps += ` × ${{fmtFlex(bu.site_factor)}}`;
          sfLblAr = ' × معامل الموقع';
          sfLblEn = ' × Site Factor';
        }}
        tailOps += fxOp + boqConvOp;
        const prodTxt = fmtFlex(bu.daily_output);
        const crewSumTxt = fmt(c.unit_cost_native);
        const outUAr = fmtUnit(bu.output_unit, 'ar');
        const outUEn = fmtUnit(bu.output_unit, 'en');
        if (terms.length === 1 && !tailOps) {{
          formula = `${{terms[0]}} ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
        }} else if (!tailOps) {{
          formula = `[${{terms.join(' + ')}}] ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
        }} else if (terms.length === 1) {{
          formula = `(${{terms[0]}} ÷ ${{prodTxt}})${{tailOps}} = ${{fmt(costWork)}}`;
        }} else {{
          formula = `([${{terms.join(' + ')}}] ÷ ${{prodTxt}})${{tailOps}} = ${{fmt(costWork)}}`;
        }}
        basisAr = `إجمالي يومية الطاقم (${{crewSumTxt}} ${{cCurAr}}) ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)${{sfLblAr}}${{fxLblAr}}${{boqConvAr}}`;
        basisEn = `Daily Crew Cost (${{crewSumTxt}} ${{cCurEn}}) ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)${{sfLblEn}}${{fxLblEn}}${{boqConvEn}}`;
      }} else if (bu && bu.type === 'equipment_productivity') {{
        const rentTxt = fmt(bu.daily_rental_mean);
        const plantTxt = fmt(c.unit_cost_native);
        const prodTxt = fmtFlex(bu.daily_output);
        const hasFuel = Number(bu.daily_fuel_cost || 0) > 0;
        const hasOp = Number(bu.daily_operator_cost || 0) > 0;
        const hasCnt = Math.abs(Number(bu.equipment_count || 1) - 1) > 1e-9;
        const hasEqSf = Math.abs(Number(bu.site_factor || 1) - 1) > 1e-9;
        const eqSfOp = hasEqSf ? ` × ${{fmtFlex(bu.site_factor)}}` : '';
        const eqSfAr = hasEqSf ? ' × معامل الموقع' : '';
        const eqSfEn = hasEqSf ? ' × Site Factor' : '';
        const eqTail = eqSfOp + fxOp + boqConvOp;
        const outUAr = fmtUnit(bu.output_unit, 'ar');
        const outUEn = fmtUnit(bu.output_unit, 'en');
        const inner = [rentTxt];
        const bAr = ['الإيجار'];
        const bEn = ['Rental'];
        if (hasFuel) {{
          inner.push(Number(bu.daily_fuel_liters || 0) > 0 && Number(bu.fuel_price_per_liter || 0) > 0
            ? `(${{fmtFlex(bu.daily_fuel_liters)}} × ${{fmt(bu.fuel_price_per_liter)}})`
            : fmt(bu.daily_fuel_cost));
          bAr.push('الوقود');
          bEn.push('Fuel');
        }}
        if (hasOp) {{
          inner.push(fmt(bu.daily_operator_cost));
          bAr.push('التشغيل');
          bEn.push('Operator');
        }}
        if (inner.length === 1 && !hasCnt && !eqTail) {{
          formula = `${{rentTxt}} ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
          basisAr = `الإيجار اليومي ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)`;
          basisEn = `Daily Rental ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)`;
        }} else {{
          const sumExpr = inner.join(' + ');
          const dailyExpr = hasCnt ? `${{fmtFlex(bu.equipment_count)}} × [${{sumExpr}}]` : (inner.length > 1 ? `[${{sumExpr}}]` : sumExpr);
          formula = eqTail
            ? `(${{dailyExpr}} ÷ ${{prodTxt}})${{eqTail}} = ${{fmt(costWork)}}`
            : `${{dailyExpr}} ÷ ${{prodTxt}} = ${{fmt(costWork)}}`;
          basisAr = hasCnt
            ? `إجمالي يومية المعدات (${{plantTxt}} ${{cCurAr}}) ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)${{eqSfAr}}${{fxLblAr}}${{boqConvAr}}`
            : `[${{bAr.join(' + ')}} = ${{plantTxt}} ${{cCurAr}}] ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)${{eqSfAr}}${{fxLblAr}}${{boqConvAr}}`;
          basisEn = hasCnt
            ? `Daily Plant Cost (${{plantTxt}} ${{cCurEn}}) ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)${{eqSfEn}}${{fxLblEn}}${{boqConvEn}}`
            : `[${{bEn.join(' + ')}} = ${{plantTxt}} ${{cCurEn}}] ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)${{eqSfEn}}${{fxLblEn}}${{boqConvEn}}`;
        }}
      }} else if (bu && bu.type === 'freight_trip') {{
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        const pUAr = fmtUnit(bu.payload_unit || c.unit, 'ar');
        const pUEn = fmtUnit(bu.payload_unit || c.unit, 'en');
        const matQTxt = fmtFlex(bu.material_qty_per_output);
        const capTxt = fmtFlex(bu.payload_capacity);
        const hasUnload = Number(bu.unloading_cost_per_trip || 0) > 0 && Number(c.commercial_discount_pct || 0) === 0 && Number(c.includes_tax_pct || 0) === 0;
        const rateExpr = hasUnload
          ? `(${{fmt(bu.trip_cost_mean)}} + ${{fmt(bu.unloading_cost_per_trip)}})`
          : fmt(c.unit_cost_native);
        const rateLblAr = hasUnload ? '(نولون النقلة + تعتيق وتشوين النقلة)' : 'تكلفة النقلة الصافية';
        const rateLblEn = hasUnload ? '(Trip Freight + Unloading)' : 'Net Trip Cost';
        formula = `(${{matQTxt}} ÷ ${{capTxt}})${{convOp}}${{lossOp}} × ${{rateExpr}}${{fxOp}}${{boqConvOp}} = ${{fmt(costWork)}}`;
        basisAr = `(كمية الخامة (${{pUAr}}) ÷ حمولة النقلة (${{capTxt}} ${{pUAr}}))${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × ${{rateLblAr}}${{fxLblAr}}${{boqConvAr}}`;
        basisEn = `(Material Qty (${{pUEn}}) ÷ Payload (${{capTxt}} ${{pUEn}}))${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × ${{rateLblEn}}${{fxLblEn}}${{boqConvEn}}`;
      }} else if (bu && bu.type === 'worker_allowance') {{
        const hasExtra = Number(bu.extra_period_cost || 0) > 0 && Number(c.commercial_discount_pct || 0) === 0 && Number(c.includes_tax_pct || 0) === 0;
        const numExpr = hasExtra
          ? `(${{fmt(bu.period_cost_mean)}} + ${{fmt(bu.extra_period_cost)}})`
          : fmt(c.unit_cost_native);
        const ws = Number(bu.workers_shared || 1);
        const dp = Number(bu.days_per_period || 1);
        let dailyExpr = numExpr;
        if (Math.abs(ws - 1) > 1e-9 && Math.abs(dp - 1) > 1e-9) dailyExpr = `[${{numExpr}} ÷ (${{fmtFlex(ws)}} × ${{fmtFlex(dp)}})]`;
        else if (Math.abs(ws - 1) > 1e-9) dailyExpr = `(${{numExpr}} ÷ ${{fmtFlex(ws)}})`;
        else if (Math.abs(dp - 1) > 1e-9) dailyExpr = `(${{numExpr}} ÷ ${{fmtFlex(dp)}})`;
        const mdTxt = fmtFlex(bu.paid_man_days);
        const wdTxt = fmt(bu.worker_day_cost);
        formula = `${{dailyExpr}} × ${{mdTxt}}${{fxOp}}${{boqConvOp}} = ${{fmt(costWork)}}`;
        basisAr = `نصيب العامل اليومي (${{wdTxt}} ${{cCurAr}}) × إجمالي عمالة البند شاملة معامل ساعات الموقع (${{mdTxt}} فرد لكل يوم)${{fxLblAr}}${{boqConvAr}}`;
        basisEn = `Daily Cost per Worker (${{wdTxt}} ${{cCurEn}}) × Site-Adjusted Man-Days (${{mdTxt}} person-day)${{fxLblEn}}${{boqConvEn}}`;
      }} else if (bu && bu.type === 'overtime_shift') {{
        const wTxt = fmt(bu.crew_daily_wage_mean);
        const stdTxt = fmtFlex(bu.standard_shift_hours);
        const otHTxt = fmtFlex(bu.overtime_hours);
        const otMTxt = fmtFlex(bu.overtime_multiplier);
        const prodTxt = fmtFlex(bu.daily_output);
        const outUAr = fmtUnit(bu.output_unit, 'ar');
        const outUEn = fmtUnit(bu.output_unit, 'en');
        let coreOt = `((${{wTxt}} ÷ ${{stdTxt}}) × ${{otHTxt}} × ${{otMTxt}})`;
        if (Number(bu.crew_headcount || 0) > 0 && Number(bu.evening_meal_per_worker || 0) > 0) {{
          coreOt = `[${{coreOt}} + (${{fmtFlex(bu.crew_headcount)}} × ${{fmt(bu.evening_meal_per_worker)}})]`;
        }}
        if (Math.abs(Number(bu.occurrence_share != null ? bu.occurrence_share : 1) - 1) > 1e-9) {{
          coreOt = `(${{fmtFlex(bu.occurrence_share)}} × ${{coreOt}})`;
        }}
        formula = `${{coreOt}} ÷ ${{prodTxt}}${{fxOp}}${{boqConvOp}} = ${{fmt(costWork)}}`;
        basisAr = `(نسبة السهرة × [علاوة ساعات السهرة + وجبة السهرة]) ÷ الإنتاجية (${{prodTxt}} ${{outUAr}} لكل يوم)${{boqConvAr}}`;
        basisEn = `(Night Share × [Overtime Wage + Evening Meal]) ÷ Daily Output (${{prodTxt}} ${{outUEn}}/day)${{boqConvEn}}`;
      }} else if (bu && bu.type === 'reuses') {{
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        formula = `(${{fmtFlex(bu.material_qty_per_use)}} ÷ ${{fmtFlex(bu.reuses_count)}})${{convOp}}${{lossOp}} × ${{fmt(c.unit_cost_native)}}${{fxOp}}${{boqConvOp}} = ${{fmt(costWork)}}`;
        basisAr = `(كمية الاستخدام (${{cUnitAr}}) ÷ مرات الاستخدام)${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × السعر الصافي${{fxLblAr}}${{boqConvAr}}`;
        basisEn = `(Qty per Use (${{cUnitEn}}) ÷ Reuses)${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × Net Rate${{fxLblEn}}${{boqConvEn}}`;
      }} else if (c.cost_basis === 'lump_sum_amortized') {{
        const denomQ = hasConv ? (Number(liveQty) * engFactor) : Number(liveQty);
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        formula = `(${{fmtFlex(c.raw_quantity_input)}}${{convOp}}${{lossOp}} × ${{fmt(c.unit_cost_native)}}${{fxOp}}) ÷ ${{fmt(denomQ)}} = ${{fmt(costWork)}}`;
        basisAr = `(كمية المقطوعية${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × السعر الصافي${{fxLblAr}}) ÷ إجمالي الكمية (${{workUAr}})`;
        basisEn = `(Lot Qty${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × Net Rate${{fxLblEn}}) ÷ Total Quantity (${{workUEn}})`;
      }} else {{
        const qWork = hasConv ? (c.eng_raw_quantity_input != null ? c.eng_raw_quantity_input : (c.raw_quantity_input / engFactor)) : c.raw_quantity_input;
        const hasConvM = Math.abs(Number(c.conversion_multiplier || 1) - 1) > 1e-9;
        const hasLoss = Math.abs(Number(c.loss_multiplier || 1) - 1) > 1e-9;
        const convOp = hasConvM ? ` × ${{fmtFlex(c.conversion_multiplier)}}` : '';
        const lossOp = hasLoss ? ` × ${{fmtFlex(c.loss_multiplier)}}` : '';
        formula = `${{fmtFlex(qWork)}}${{convOp}}${{lossOp}} × ${{fmt(c.unit_cost_native)}}${{fxOp}} = ${{fmt(costWork)}}`;
        basisAr = `الكمية (${{cUnitAr}})${{hasConvM ? ' × معامل التحويل' : ''}}${{lossLbls.ar}} × السعر الصافي${{fxLblAr}}`;
        basisEn = `Qty (${{cUnitEn}})${{hasConvM ? ' × Conv Mult' : ''}}${{lossLbls.en}} × Net Rate${{fxLblEn}}`;
      }}

      rawEntries.push({{
        kind: 'component',
        pillar: cPillar,
        stageOrder: st.order,
        stageName: st.name,
        titleAr: sanitizeRtlText(c.name),
        titleEn: c.name,
        basisAr,
        basisEn,
        formula,
        unitAr: workRateAr,
        unitEn: workRateEn,
        amountWork: costWork,
        amountBoqSc: costSc,
      }});

      compCostScMap[c.id] = (compCostScMap[c.id] || 0n) + costSc;
      return {{
        ...c,
        effNetQty: netQtyNum,
        grossQty: Number(scaledToDecStr(grossQtySc)),
        cost: nCalc(costSc),
        costWork,
      }};
    }});

    let addersTotalSc = 0n;
    const adders = (st.percentage_adders || []).map((a) => {{
      let baseSc = stageDirectSc;
      if (a.basis === 'stage_total') baseSc = stageDirectSc + addersTotalSc;
      else if (a.basis === 'cumulative_cost') baseSc = runningNetSc + stageDirectSc + addersTotalSc;
      const amtSc = rCalc(mulScaled(baseSc, a.pct));
      addersTotalSc += amtSc;
      const aConf = a.confidence || 'assumed';
      confTotalsSc[aConf] = (confTotalsSc[aConf] || 0n) + amtSc;

      const baseWork = nCur(mulScaled(baseSc, scaleToWorkSc));
      const amtWork = nCur(mulScaled(amtSc, scaleToWorkSc));
      const pctTxt = fmtFlex(Number(a.pct) * 100);
      const aPillar = Number(a.pillar || (hasPillars ? 6 : 0));
      rawEntries.push({{
        kind: 'adder',
        pillar: aPillar,
        stageOrder: st.order,
        stageName: st.name,
        titleAr: sanitizeRtlText(a.name),
        titleEn: a.name,
        basisAr: 'وعاء الاحتساب × النسبة المئوية',
        basisEn: 'Base Amount × Percentage',
        formula: `${{fmt(baseWork)}} × ${{pctTxt}}% = ${{fmt(amtWork)}}`,
        unitAr: workRateAr,
        unitEn: workRateEn,
        amountWork: amtWork,
        amountBoqSc: amtSc,
      }});
      return {{ ...a, amt: nCalc(amtSc), amtWork }};
    }});

    const preMarginSc = stageDirectSc + addersTotalSc;
    let marginAmtSc = 0n;
    if (st.margin && Number(st.margin.pct) > 0) {{
      let mbaseSc = runningNetSc + preMarginSc;
      if (st.margin.basis === 'stage_direct') mbaseSc = stageDirectSc;
      else if (st.margin.basis === 'stage_total') mbaseSc = preMarginSc;
      const mpctSc = toScaled(st.margin.pct);
      const rawMSc = st.margin.mode === 'markup'
        ? mulScaled(mbaseSc, mpctSc)
        : divScaled(mbaseSc, DEC_SCALE - mpctSc) - mbaseSc;
      marginAmtSc = rCalc(rawMSc);
      totalMarginsSc += marginAmtSc;
      const mConf = st.margin.confidence || 'benchmark';
      confTotalsSc[mConf] = (confTotalsSc[mConf] || 0n) + marginAmtSc;

      const baseWork = nCur(mulScaled(mbaseSc, scaleToWorkSc));
      const mWork = nCur(mulScaled(marginAmtSc, scaleToWorkSc));
      const pctTxt = fmtFlex(Number(st.margin.pct) * 100);
      const mPillar = Number(st.margin.pillar || st.margin_pillar || (stDefaultPillar || (hasPillars ? 6 : 0)));
      rawEntries.push({{
        kind: 'margin',
        pillar: mPillar,
        stageOrder: st.order,
        stageName: st.name,
        titleAr: `هامش مرحلة: ${{sanitizeRtlText(st.actor)}}`,
        titleEn: st.margin.label || `Markup: ${{st.actor}}`,
        basisAr: st.margin.mode === 'markup' ? 'التكلفة الخاضعة للهامش × نسبة الإضافة' : '[التكلفة ÷ (1 - نسبة الهامش)] - التكلفة',
        basisEn: st.margin.mode === 'markup' ? 'Applicable Base × Markup %' : '[Base ÷ (1 - Margin %)] - Base',
        formula: st.margin.mode === 'markup'
          ? `${{fmt(baseWork)}} × ${{pctTxt}}% = ${{fmt(mWork)}}`
          : `[${{fmt(baseWork)}} ÷ (1 - ${{pctTxt}}%)] - ${{fmt(baseWork)}} = ${{fmt(mWork)}}`,
        unitAr: workRateAr,
        unitEn: workRateEn,
        amountWork: mWork,
        amountBoqSc: marginAmtSc,
      }});
    }}

    let nonRecTaxSc = 0n;
    let recTaxSc = 0n;
    let stageHasOwnRecTax = false;
    const stTaxes = (Array.isArray(st.taxes) && st.taxes.length > 0) ? st.taxes : (st.tax ? [st.tax] : []);
    const computedTaxes = [];
    stTaxes.forEach((tx) => {{
      if (!tx) return;
      const tpctNum = Number(tx.pct || 0);
      const isRec = tx.recoverable !== false;
      if (isRec && tpctNum === 0 && tx.basis === 'cumulative_cost') {{
        hasExplicitZeroCumRecTax = true;
      }}
      let tbaseSc = runningNetSc + preMarginSc + marginAmtSc;
      if (tx.basis === 'stage_direct') tbaseSc = stageDirectSc;
      else if (tx.basis === 'stage_total') tbaseSc = preMarginSc + marginAmtSc;
      const tamtSc = tpctNum > 0 ? rCalc(mulScaled(tbaseSc, tx.pct)) : 0n;
      if (isRec) {{
        if (tpctNum > 0) {{
          recTaxSc += tamtSc;
          totalRecTaxSc += tamtSc;
          stageHasOwnRecTax = true;
          if (tx.basis === 'cumulative_cost') hasCumRecStageTax = true;
        }}
        computedTaxes.push({{ ...tx, amt: nCalc(tamtSc), amtWork: nCur(mulScaled(tamtSc, scaleToWorkSc)) }});
      }} else if (tpctNum > 0) {{
        nonRecTaxSc += tamtSc;
        totalNonRecTaxSc += tamtSc;
        const tConf = tx.confidence || 'official_index';
        confTotalsSc[tConf] = (confTotalsSc[tConf] || 0n) + tamtSc;
        const baseWork = nCur(mulScaled(tbaseSc, scaleToWorkSc));
        const tWork = nCur(mulScaled(tamtSc, scaleToWorkSc));
        const pctTxt = fmtFlex(tpctNum * 100);
        rawEntries.push({{
          kind: 'non_rec_tax',
          pillar: hasPillars ? 6 : 0,
          stageOrder: st.order,
          stageName: st.name,
          titleAr: sanitizeRtlText(tx.name),
          titleEn: tx.name,
          basisAr: 'الوعاء الخاضع × نسبة الضريبة غير المستردة',
          basisEn: 'Taxable Base × Non-Recoverable Tax %',
          formula: `${{fmt(baseWork)}} × ${{pctTxt}}% = ${{fmt(tWork)}}`,
          unitAr: workRateAr,
          unitEn: workRateEn,
          amountWork: tWork,
          amountBoqSc: tamtSc,
        }});
        computedTaxes.push({{ ...tx, amt: nCalc(tamtSc), amtWork: tWork }});
      }}
    }});

    stageEmbRecRecords.push({{ embRecSc: stageEmbRecSc, hasOwnRecTax: stageHasOwnRecTax }});
    const stageNetSc = preMarginSc + marginAmtSc + nonRecTaxSc;
    runningNetSc += stageNetSc;
    stageExecMeta.push({{ stageDirectSc, compCostScMap }});

    return {{
      ...st,
      comps,
      adders,
      computedTaxes,
      marginAmt: nCalc(marginAmtSc),
      marginAmtWork: nCur(mulScaled(marginAmtSc, scaleToWorkSc)),
      recTax: nCalc(recTaxSc),
      nonRecTax: nCalc(nonRecTaxSc),
      stageNet: nCalc(stageNetSc),
      stageWork: nCur(mulScaled(stageNetSc, scaleToWorkSc)),
      cumNet: nCalc(runningNetSc),
    }};
  }});

  const liveSteps = [];
  const livePillars = [];
  let stepNo = 0;
  let runningWorkCostSc = 0n;

  if (hasPillars) {{
    [1, 2, 3, 4, 5, 6].forEach((pIdx) => {{
      const pEnts = rawEntries.filter((e) => e.pillar === pIdx);
      if (pEnts.length === 0) return;
      let pBoqSc = 0n;
      const pTerms = [];
      pEnts.forEach((ent) => {{
        stepNo += 1;
        pBoqSc += ent.amountBoqSc;
        pTerms.push(fmt(ent.amountWork));
        liveSteps.push({{
          step: stepNo,
          pillar: pIdx,
          titleAr: ent.titleAr,
          titleEn: ent.titleEn,
          basisAr: ent.basisAr,
          basisEn: ent.basisEn,
          formula: ent.formula,
          unitAr: ent.unitAr,
          unitEn: ent.unitEn,
          isSubtotal: false,
          isTotal: false,
        }});
      }});
      const pWorkSc = hasConv ? roundDecScaled(mulScaled(pBoqSc, scaleToWorkSc), curDec) : roundDecScaled(pBoqSc, curDec);
      const pWorkSum = scaledToNumDec(pWorkSc, curDec);
      runningWorkCostSc += pWorkSc;
      const runningWorkCost = scaledToNumDec(runningWorkCostSc, curDec);
      const pDef = PILLAR_DEFS[pIdx];
      stepNo += 1;
      const subFormula = pTerms.length > 1 ? `${{pTerms.join(' + ')}} = ${{fmt(pWorkSum)}}` : fmt(pWorkSum);
      liveSteps.push({{
        step: stepNo,
        pillar: pIdx,
        titleAr: `إجمالي ${{pDef.ar}}`,
        titleEn: `Subtotal - ${{pDef.en}}`,
        basisAr: `مجموع عناصر المحور (الإجمالي التراكمي: ${{fmt(runningWorkCost)}} ${{workRateAr}})`,
        basisEn: `Sum of pillar items (Cumulative: ${{fmt(runningWorkCost)}} ${{workRateEn}})`,
        formula: subFormula,
        unitAr: workRateAr,
        unitEn: workRateEn,
        isSubtotal: true,
        isTotal: false,
      }});
      livePillars.push({{
        pillar: pIdx,
        titleAr: pDef.ar,
        titleEn: pDef.en,
        amountWork: pWorkSum,
        amountBoq: nCalc(pBoqSc),
        items: pEnts.map((e) => ({{ kind: e.kind, titleAr: e.titleAr, titleEn: e.titleEn, amountWork: e.amountWork, amountBoq: nCalc(e.amountBoqSc) }})),
      }});
    }});
    rawEntries.filter((e) => !PILLAR_DEFS[e.pillar]).forEach((ent) => {{
      stepNo += 1;
      runningWorkCostSc += roundDecScaled(toScaled(ent.amountWork), curDec);
      liveSteps.push({{
        step: stepNo,
        pillar: 0,
        titleAr: ent.titleAr,
        titleEn: ent.titleEn,
        basisAr: ent.basisAr,
        basisEn: ent.basisEn,
        formula: ent.formula,
        unitAr: ent.unitAr,
        unitEn: ent.unitEn,
        isSubtotal: false,
        isTotal: false,
      }});
    }});
  }} else {{
    computedStages.forEach((st) => {{
      const stEnts = rawEntries.filter((e) => e.stageOrder === st.order);
      stEnts.forEach((ent) => {{
        stepNo += 1;
        liveSteps.push({{
          step: stepNo,
          pillar: 0,
          titleAr: ent.titleAr,
          titleEn: ent.titleEn,
          basisAr: ent.basisAr,
          basisEn: ent.basisEn,
          formula: ent.formula,
          unitAr: ent.unitAr,
          unitEn: ent.unitEn,
          isSubtotal: false,
          isTotal: false,
        }});
      }});
      const stageWork = st.stageWork;
      runningWorkCostSc += roundDecScaled(toScaled(stageWork), curDec);
      const runningWorkCost = scaledToNumDec(runningWorkCostSc, curDec);
      if (totalStageCount > 1) {{
        stepNo += 1;
        const stTerms = stEnts.map((e) => fmt(e.amountWork));
        const subFormula = stTerms.length > 1 ? `${{stTerms.join(' + ')}} = ${{fmt(stageWork)}}` : fmt(stageWork);
        liveSteps.push({{
          step: stepNo,
          pillar: 0,
          titleAr: `إجمالي مرحلة: ${{sanitizeRtlText(st.name)}}`,
          titleEn: `Stage Subtotal: ${{st.name}}`,
          basisAr: `مجموع بنود المرحلة (الإجمالي التراكمي: ${{fmt(runningWorkCost)}} ${{workRateAr}})`,
          basisEn: `Sum of stage items (Cumulative: ${{fmt(runningWorkCost)}} ${{workRateEn}})`,
          formula: subFormula,
          unitAr: workRateAr,
          unitEn: workRateEn,
          isSubtotal: true,
          isTotal: false,
        }});
      }}
    }});
  }}

  const runningNet = nCalc(runningNetSc);
  const netEngRate = hasConv ? nCur(mulScaled(runningNetSc, scaleToWorkSc)) : nCur(runningNetSc);
  const totalProjectNetSc = roundDecScaled(mulScaled(runningNetSc, liveQty), curDec);
  const totalProjectNet = scaledToNumDec(totalProjectNetSc, curDec);

  if (hasConv) {{
    stepNo += 1;
    liveSteps.push({{
      step: stepNo,
      pillar: 0,
      isFinalConv: true,
      titleAr: `تحويل التكلفة المباشرة من ${{workUAr}} إلى وحدة المقايسة ${{itemUAr}}`,
      titleEn: `Convert Direct Cost from ${{workUEn}} to BOQ Unit ${{itemUEn}}`,
      basisAr: `تكلفة ${{workUAr}} × معامل التحويل لوحدة المقايسة`,
      basisEn: `Cost per ${{workUEn}} × Conversion Factor`,
      formula: `${{fmt(netEngRate)}} × ${{fmtFlex(engFactor)}} = ${{fmt(runningNet)}}`,
      unitAr: boqRateAr,
      unitEn: boqRateEn,
      isSubtotal: false,
      isTotal: true,
    }});
  }}
  if (Number(liveQty) !== 1) {{
    stepNo += 1;
    liveSteps.push({{
      step: stepNo,
      pillar: 0,
      isFinalConv: true,
      titleAr: `إجمالي التكلفة المباشرة لكامل الكمية (${{fmtFlex(liveQty)}} ${{itemUAr}})`,
      titleEn: `Total Direct Cost for Full Quantity (${{fmtFlex(liveQty)}} ${{itemUEn}})`,
      basisAr: `تكلفة وحدة المقايسة (${{itemUAr}}) × إجمالي كمية المقايسة`,
      basisEn: `Net Unit Cost (${{itemUEn}}) × Full BOQ Quantity`,
      formula: `${{fmt(runningNet)}} × ${{fmtFlex(liveQty)}} = ${{fmt(totalProjectNet)}}`,
      unitAr: curAr,
      unitEn: curEn,
      isSubtotal: false,
      isTotal: true,
    }});
  }}

  const aaceClass = classifyAaceScaled(confTotalsSc, runningNetSc);
  const bandCfg = AACE_BANDS[aaceClass] || AACE_BANDS['Class 5'];
  const lowMultSc = toScaled(1 + bandCfg.lowPct / 100);
  const highMultSc = toScaled(1 + bandCfg.highPct / 100);
  const lowRateSc = roundDecScaled(mulScaled(runningNetSc, lowMultSc), curDec);
  const highRateSc = roundDecScaled(mulScaled(runningNetSc, highMultSc), curDec);

  const uncoveredEmbRecSc = (hasCumRecStageTax || hasExplicitZeroCumRecTax)
    ? 0n
    : stageEmbRecRecords.reduce((acc, rec) => acc + (rec.hasOwnRecTax ? 0n : rec.embRecSc), 0n);
  const effectiveRecTaxSc = totalRecTaxSc + uncoveredEmbRecSc;
  const grossRateSc = runningNetSc + effectiveRecTaxSc;
  const combinedNonRecSc = totalNonRecTaxSc + totalEmbNonRecSc;

  let liveExecCmp = null;
  if (curState.execution_comparison) {{
    const ecMeta = curState.execution_comparison;
    const subIds = new Set(ecMeta.subcontractor_stage_ids || []);
    const wageIds = new Set(ecMeta.direct_wage_component_ids || []);
    const insPct = Number((curState.project && curState.project.direct_labor_social_insurance_pct != null)
      ? curState.project.direct_labor_social_insurance_pct
      : (ecMeta.direct_labor_social_insurance_pct || 0));
    let totalWageSc = 0n;
    let inhRunningSc = 0n;
    computedStages.forEach((st, stIdx) => {{
      const meta = stageExecMeta[stIdx];
      const stDirSc = meta.stageDirectSc;
      let stPreMSc;
      let stMarginSc = 0n;
      if (subIds.has(st.id)) {{
        let stWageSc = 0n;
        (st.comps || []).forEach((c) => {{
          if (wageIds.has(c.id)) stWageSc += (meta.compCostScMap[c.id] || 0n);
        }});
        totalWageSc += stWageSc;
        const stInsSc = rCalc(mulScaled(stWageSc, insPct));
        stPreMSc = stDirSc + stInsSc;
      }} else {{
        let stAdTotSc = 0n;
        (st.adders || []).forEach((ad) => {{
          let abSc = stDirSc;
          if (ad.basis === 'stage_total') abSc = stDirSc + stAdTotSc;
          else if (ad.basis === 'cumulative_cost') abSc = inhRunningSc + stDirSc + stAdTotSc;
          stAdTotSc += rCalc(mulScaled(abSc, ad.pct));
        }});
        stPreMSc = stDirSc + stAdTotSc;
        if (st.margin && Number(st.margin.pct) > 0) {{
          let mbSc = inhRunningSc + stPreMSc;
          if (st.margin.basis === 'stage_direct') mbSc = stDirSc;
          else if (st.margin.basis === 'stage_total') mbSc = stPreMSc;
          const mpSc = toScaled(st.margin.pct);
          stMarginSc = rCalc(
            st.margin.mode === 'markup'
              ? mulScaled(mbSc, mpSc)
              : (divScaled(mbSc, DEC_SCALE - mpSc) - mbSc)
          );
        }}
      }}
      let stNonRecSc = 0n;
      const stTaxesEc = (Array.isArray(st.taxes) && st.taxes.length > 0) ? st.taxes : (st.tax ? [st.tax] : []);
      stTaxesEc.forEach((tx) => {{
        if (!tx || tx.recoverable !== false || !(Number(tx.pct || 0) > 0)) return;
        let tbSc = inhRunningSc + stPreMSc + stMarginSc;
        if (tx.basis === 'stage_direct') tbSc = stDirSc;
        else if (tx.basis === 'stage_total') tbSc = stPreMSc + stMarginSc;
        stNonRecSc += rCalc(mulScaled(tbSc, tx.pct));
      }});
      inhRunningSc += stPreMSc + stMarginSc + stNonRecSc;
    }});
    const inhInsSc = rCalc(mulScaled(totalWageSc, insPct));
    const inhNetSc = inhRunningSc;
    const inhNetBoq = nCalc(inhNetSc);
    const inhNetWork = hasConv ? nCur(mulScaled(inhNetSc, scaleToWorkSc)) : nCur(inhNetSc);
    const inhTotSc = roundDecScaled(mulScaled(inhNetSc, liveQty), curDec);
    const inhTot = scaledToNumDec(inhTotSc, curDec);
    const savBoqSc = runningNetSc - inhNetSc;
    const savBoq = nCalc(savBoqSc);
    const savWork = round2(netEngRate - inhNetWork, curDec);
    const savTot = scaledToNumDec(totalProjectNetSc - inhTotSc, curDec);
    const savPct = runningNet > 0 ? Math.round((savBoq / runningNet) * 10000) / 100 : 0;
    liveExecCmp = {{
      insPct,
      insBoq: nCalc(inhInsSc),
      insWork: hasConv ? nCur(mulScaled(inhInsSc, scaleToWorkSc)) : nCur(inhInsSc),
      subBoq: runningNet,
      subWork: netEngRate,
      subTot: totalProjectNet,
      inhBoq: inhNetBoq,
      inhWork: inhNetWork,
      inhTot,
      savBoq,
      savWork,
      savTot,
      savPct,
    }};
  }}

  return {{
    runningNet,
    netEngRate,
    totalProjectNet,
    totalRecTax: nCalc(effectiveRecTaxSc),
    stageRecTax: nCalc(totalRecTaxSc),
    totalEmbRecTax: nCalc(totalEmbRecSc),
    totalNonRecTax: nCalc(combinedNonRecSc),
    grossRate: nCalc(grossRateSc),
    totalMargins: nCalc(totalMarginsSc),
    aaceClass,
    aaceLabel: bandCfg.label,
    lowRate: scaledToNumDec(lowRateSc, curDec),
    highRate: scaledToNumDec(highRateSc, curDec),
    liveQty: Number(liveQty),
    computedStages,
    liveSteps,
    livePillars,
    liveExecCmp,
  }};
}}

function computeLiveBreakpoints(curState, baseRes, anchorQty) {{
  const baseQty = Number(baseRes.liveQty || 1);
  const refQty = (anchorQty != null && Number.isFinite(Number(anchorQty)) && Number(anchorQty) > 0)
    ? Number(anchorQty)
    : baseQty;
  const mults = [0.25, 1.0, 2.5];
  const origLiveQty = curState.project._live_qty;
  const out = [];
  try {{
    let anchorRes = baseRes;
    if (Math.abs(refQty - baseQty) > 1e-9) {{
      curState.project._live_qty = refQty;
      anchorRes = computeGraphState(curState);
    }}
    const anchorNet = anchorRes.runningNet;
    for (const m of mults) {{
      if (m === 1.0) {{
        out.push({{
          mult: 1.0,
          qty: refQty,
          netBoq: anchorRes.runningNet,
          netWork: anchorRes.netEngRate,
          totalProj: anchorRes.totalProjectNet,
          deltaPct: 0,
        }});
      }} else {{
        const qSc = mulScaled(refQty, m);
        const qStr = scaledToDecStr(qSc);
        const qNum = Number(qStr);
        const q = qNum > 1e-6 ? qNum : 1e-6;
        curState.project._live_qty = qNum > 1e-6 ? qStr : 1e-6;
        const r = computeGraphState(curState);
        const dp = anchorNet > 0 ? Math.round(((r.runningNet - anchorNet) / anchorNet) * 10000) / 100 : 0;
        out.push({{
          mult: m,
          qty: q,
          netBoq: r.runningNet,
          netWork: r.netEngRate,
          totalProj: r.totalProjectNet,
          deltaPct: dp,
        }});
      }}
    }}
  }} finally {{
    if (origLiveQty === undefined) delete curState.project._live_qty;
    else curState.project._live_qty = origLiveQty;
  }}
  return out;
}}

function detectAssemblyKind(proj, stages) {{
  const titleTxt = String((proj && proj.item_name) || '').toLowerCase();
  const specTxt = String((proj && proj.specification_summary) || '').toLowerCase();
  const compParts = [];
  (stages || []).forEach((st) => {{
    compParts.push(String(st.name || ''));
    (st.components || []).slice(0, 4).forEach((c) => compParts.push(String(c.name || '')));
  }});
  const bodyTxt = compParts.join(' ').toLowerCase();

  const rules = [
    {{
      kind: 'curtain_wall',
      strong: /(curtain\\s*wall|unitized\\s*facade|stick\\s*facade|structural\\s*glazing|low-e\\s*(?:argon\\s*)?dgu|mullion|واجهة\\s*ستائرية|واجهات\\s*زجاجية|ستائرية|كرتن\\s*وول)/,
      weak: /(facade|glazing|transom|spider\\s*glass|واجهات|زجاج\\s*مزدوج)/,
    }},
    {{
      kind: 'infrastructure',
      strong: /(asphalt|wearing\\s*course|roadway|pavement|interlocking\\s*(?:concrete\\s*)?paver|kerbstone|curbstone|stormwater|culvert|highway|أسفلت|طبقة\\s*أسفلت|إنترلوك|انترلوك|بلاط\\s*إنترلوك|بردورة|بردورات|صرف\\s*أمطار|طرق|رصف)/,
      weak: /(tack\\s*coat|prime\\s*coat|marshall|paver|subbase|فنشر|هراسات|مارشال)/,
    }},
    {{
      kind: 'plumbing_ff',
      strong: /(sprinkler|fire[\\s-]*fight|fire\\s*pump|ul\\s*\\/\\s*fm|jockey\\s*pump|ppr\\b|water\\s*supply\\s*pip|soil\\s*&?\\s*waste|drainage\\s*pip|sanitary\\s*ware|رشاشات\\s*إطفاء|إطفاء\\s*حريق|طلمبات\\s*إطفاء|تغذية\\s*مياه|صرف\\s*صحي|مواسير\\s*صرف\\s*صحي)/,
      weak: /(hydrostatic|hydrotest|electrofusion|grooved\\s*coupling|isolation\\s*valve|ضغط\\s*هيدروستاتيكي|محابس|صحية)/,
    }},
    {{
      kind: 'electrical',
      strong: /(xlpe|armored\\s*(?:xlpe|power|mv|lv)?\\s*cable|power\\s*cable|switchgear|\\bmdb\\b|\\bsmdb\\b|busbar|\\bacb\\b|conduit\\s*&?\\s*.*wiring|wiring\\s*(?:power\\s*)?socket|led\\s*(?:troffer|lighting|fixture|luminaire)|\\bdali\\b|earthing|lightning\\s*protection|كابل\\s*كهرباء|لوحة\\s*توزيع|مخرج\\s*قوى|أسلاك\\s*نحاس|كشاف\\s*إضاءة|تمديدات\\s*كهربا)/,
      weak: /(cable\\s*trench|megger|circuit\\s*breaker|luminaire|distribution\\s*board|ميجر|نهايات\\s*كابلات|علبة\\s*ماجيك|قاطع\\s*رئيسي)/,
    }},
    {{
      kind: 'hvac_mech',
      strong: /(hvac|ductwork|\\bgi\\b\\s*.*duct|rectangular\\s*.*duct|chilled[\\s-]*water|chiller|\\bahu\\b|\\bfcu\\b|\\bvrf\\b|air\\s*handling\\s*unit|tab\\s*commissioning|مجاري\\s*هواء|صاج\\s*مجلفن|مياه\\s*مثلجة|تشيلر|مناولة\\s*هواء|تكييف)/,
      weak: /(flanges|spring\\s*isolator|elastomeric\\s*insulation|screw\\s*chiller|vfd|فلانشات|موانع\\s*الاهتزاز|طن\\s*تبريد)/,
    }},
    {{
      kind: 'steel_civil',
      strong: /(structural\\s*steel|steel\\s*(?:roof\\s*)?truss|portal\\s*frame|\\bs355\\b|\\bs275\\b|shot[\\s-]*blast|excavation|dewatering|sheet[\\s-]*pile|shoring|wellpoint|secant\\s*pile|جمالون|جمالونات|حديد\\s*إنشائي|حفر\\s*أساسات|سند\\s*جوانب|نزح\\s*المياه|خوازيق)/,
      weak: /(i-beam|h-beam|truss|erection|trench\\s*excavation|حفر)/,
    }},
    {{
      kind: 'arch_finishes',
      strong: /(porcelain|ceramic\\s*tile|marble\\s*floor|granite\\s*floor|gypsum\\s*board|drywall|acoustic\\s*partition|clay\\s*(?:brick|block)|blockwork|masonry\\s*wall|plastering|waterproofing\\s*membrane|bituminous\\s*waterproof|torch[\\s-]*on|\\bsbs\\b.*waterproof|fire[\\s-]*rated\\s*door|بورسلين|سيراميك|رخام|جبسوم\\s*بورد|قواطيع|مباني\\s*طوب|طوب\\s*طفلي|محارة|عزل\\s*مائي|لفائف\\s*بيتومين)/,
      weak: /(grout|wall\\s*ties|c-stud|primer\\s*&?\\s*protection\\s*board|سقية|كانات\\s*التثبيت|برايمر)/,
    }},
    {{
      kind: 'concrete_blinding',
      strong: /((?:plain|blinding|lean|mass)\\s+concrete|concrete\\s+blinding|خرسانة\\s*عادية|خرسانة\\s*نظافة|فرشة\\s*نظافة|لزوم\\s*النظافة)/,
      weak: /(blinding|نظافة|فرشة\\s*خرسانة)/,
    }},
    {{
      kind: 'concrete_rc',
      strong: /(reinforced\\s*concrete|\\brc\\b\\s*(?:raft|slab|column|beam|wall|foundation)|raft\\s*foundation|hollow[\\s-]*core\\s*concrete|precast.*concrete\\s*slab|post[\\s-]*tension|bonded\\s*post[\\s-]*tension|pt\\s*tendon|concrete\\s*slab|خرسانة\\s*مسلحة|لبشة\\s*خرسانة|بلاطات\\s*خرسانة\\s*سابقة\\s*الصب|سابقة\\s*الإجهاد|كابلات\\s*سابقة\\s*الإجهاد)/,
      weak: /(rebar|formwork|ready[\\s-]*mix|concrete|حديد\\s*تسليح|صب\\s*خرسانة|خرسانة)/,
    }},
  ];

  let bestKind = 'universal';
  let bestScore = 0;
  for (const r of rules) {{
    let sc = 0;
    if (r.strong.test(titleTxt)) sc += 20;
    else if (r.weak.test(titleTxt)) sc += 8;
    if (r.strong.test(specTxt)) sc += 8;
    else if (r.weak.test(specTxt)) sc += 3;
    if (r.strong.test(bodyTxt)) sc += 3;
    else if (r.weak.test(bodyTxt)) sc += 1;
    // Prevent blinding concrete from being overridden by generic concrete_rc
    if (r.kind === 'concrete_blinding' && /(reinforced|rebar|precast|post[\\s-]*tension|مسلحة|حديد\\s*تسليح|سابقة\\s*الصب)/.test(titleTxt)) {{
      sc = 0;
    }}
    if (sc > bestScore) {{
      bestScore = sc;
      bestKind = r.kind;
    }}
  }}
  return bestScore >= 3 ? bestKind : 'universal';
}}

function stripPillarPrefix(title) {{
  return String(title || '')
    .replace(/^Pillar\\s*\\d+\\s*[:\\-]\\s*/i, '')
    .replace(/^المحور\\s*(?:الأول|الثاني|الثالث|الرابع|الخامس|السادس|\\d+)\\s*[:\\-]\\s*/i, '')
    .trim();
}}

function buildVisualLayers(res) {{
  if (res.livePillars && res.livePillars.length > 0) {{
    return res.livePillars.map((p) => {{
      const itemsAll = p.items || [];
      const topItems = itemsAll.slice().sort((a, b) => b.amountBoq - a.amountBoq).slice(0, 4);
      const isSub = p.pillar === 6;
      const peelItems = isSub ? itemsAll.filter((it) => it.kind !== 'non_rec_tax') : [];
      const peelBoq = isSub ? round2(peelItems.reduce((acc, it) => acc + Number(it.amountBoq || 0), 0)) : 0;
      const peelWork = isSub ? round2(peelItems.reduce((acc, it) => acc + Number(it.amountWork || 0), 0)) : 0;
      return {{
        idx: p.pillar,
        code: `P${{p.pillar}}`,
        titleAr: stripPillarPrefix(p.titleAr),
        titleEn: stripPillarPrefix(p.titleEn),
        amountBoq: p.amountBoq,
        amountWork: p.amountWork,
        peelAmountBoq: peelBoq,
        peelAmountWork: peelWork,
        isSubconLayer: isSub && peelBoq > 0,
        topItems,
      }};
    }});
  }}
  const allStages = res.computedStages || [];
  const stageToLayer = (st, idx) => {{
    const topItems = (st.comps || []).slice().sort((a, b) => b.cost - a.cost).slice(0, 4).map((c) => ({{
      kind: 'component',
      titleAr: sanitizeRtlText(c.name),
      titleEn: c.name,
      amountWork: c.costWork,
      amountBoq: c.cost,
    }}));
    const marginBoq = round2(st.marginAmt || 0);
    const marginWork = round2(st.marginAmtWork || 0);
    return {{
      idx: idx + 1,
      code: `S${{idx + 1}}`,
      titleAr: sanitizeRtlText(st.name),
      titleEn: st.name,
      amountBoq: st.stageNet,
      amountWork: st.stageWork,
      peelAmountBoq: marginBoq,
      peelAmountWork: marginWork,
      isSubconLayer: marginBoq > 0,
      topItems,
    }};
  }};
  if (allStages.length <= 6) {{
    return allStages.map(stageToLayer);
  }}
  const head = allStages.slice(0, 5).map(stageToLayer);
  const tail = allStages.slice(5);
  const tailBoq = round2(tail.reduce((acc, st) => acc + Number(st.stageNet || 0), 0));
  const tailWork = round2(tail.reduce((acc, st) => acc + Number(st.stageWork || 0), 0));
  const tailMarginBoq = round2(tail.reduce((acc, st) => acc + Number(st.marginAmt || 0), 0));
  const tailMarginWork = round2(tail.reduce((acc, st) => acc + Number(st.marginAmtWork || 0), 0));
  const tailItems = tail.flatMap((st) => (st.comps || []).map((c) => ({{
    kind: 'component',
    titleAr: sanitizeRtlText(c.name),
    titleEn: c.name,
    amountWork: c.costWork,
    amountBoq: c.cost,
  }}))).sort((a, b) => b.amountBoq - a.amountBoq).slice(0, 4);
  head.push({{
    idx: 6,
    code: 'S6+',
    titleAr: `مراحل أخرى (${{tail.length}})`,
    titleEn: `Other Stages (${{tail.length}})`,
    amountBoq: tailBoq,
    amountWork: tailWork,
    peelAmountBoq: tailMarginBoq,
    peelAmountWork: tailMarginWork,
    isSubconLayer: tailMarginBoq > 0,
    topItems: tailItems,
  }});
  return head;
}}

function getTotalPeelBoq(layers) {{
  return round2((layers || []).reduce((acc, lay) => acc + Number(lay.peelAmountBoq || 0), 0));
}}

function computeDisplayNet(res, peelActive, layers) {{
  const ls = layers || buildVisualLayers(res);
  const peelBoq = getTotalPeelBoq(ls);
  return (peelActive && peelBoq > 0) ? Math.max(0, round2(res.runningNet - peelBoq)) : res.runningNet;
}}

function computeMaterialSensitivity(curState, peelActive) {{
  const stages = curState.stages || [];
  const hasP1 = stages.some((st) =>
    (st.components || []).some((c) => Number(c.pillar || st.pillar || 0) === 1)
  );
  const hasMat = stages.some((st) =>
    (st.components || []).some((c) => String(c.category || '').toLowerCase() === 'material')
  );
  const matchesTarget = (c, st, sIdx) => {{
    if (hasP1) return Number(c.pillar || st.pillar || 0) === 1;
    if (hasMat) return String(c.category || '').toLowerCase() === 'material';
    return sIdx === 0;
  }};

  return [
    {{ sh: -0.10, multStr: '0.9' }},
    {{ sh: 0.10, multStr: '1.1' }},
    {{ sh: 0.20, multStr: '1.2' }},
  ].map(({{ sh, multStr }}) => {{
    const cloned = JSON.parse(JSON.stringify(curState));
    (cloned.stages || []).forEach((st, sIdx) => {{
      (st.components || []).forEach((c) => {{
        if (matchesTarget(c, st, sIdx)) {{
          const baseUc = (!c._edited && c.unit_cost_native_exact != null && Number(c.unit_cost_native_exact) === Number(c.unit_cost_native))
            ? c.unit_cost_native_exact
            : (c.unit_cost_native || 0);
          c.unit_cost_native = scaledToDecStr(mulScaled(baseUc, multStr));
          c.unit_cost_native_exact = null;
          c.raw_unit_cost_exact = null;
          c._edited = true;
        }}
      }});
    }});
    const r = computeGraphState(cloned);
    return {{
      sh,
      rate: computeDisplayNet(r, Boolean(peelActive)),
      runningNet: r.runningNet,
    }};
  }});
}}

function formatRangeBadge(low, high, cur, t) {{
  if (low == null || high == null || Math.abs(Number(high) - Number(low)) < 1e-6) {{
    return `<span class="range-pill">${{escHtml(t.fixedTariff)}}</span>`;
  }}
  const curDisp = fmtCurrency(cur, uiLang);
  if (uiLang === 'ar') {{
    return `<span class="range-pill">${{fmt(low)}} إلى ${{fmt(high)}} ${{escHtml(curDisp)}}</span>`;
  }}
  return `<span class="range-pill"><bdi dir="ltr">${{fmt(low)}} - ${{fmt(high)}}</bdi> <span>${{escHtml(curDisp)}}</span></span>`;
}}

function renderAssemblySection2D(kind, layers, activeIdx) {{
  const pick = (p) => (layers.some((l) => l.idx === p) ? p : (layers[0] ? layers[0].idx : 1));
  const op = (list) => (list.includes(activeIdx) ? '1' : '0.45');
  const isAr = uiLang === 'ar';
  const fnt = isAr ? 'Thmanyah Sans, system-ui, sans-serif' : 'JetBrains Mono, monospace';
  const p6Txt = peelMarginActive
    ? (isAr ? 'تم فصل هامش مقاول الباطن' : 'P6 SUBCON MARGIN PEELED')
    : (isAr ? 'غلاف هامش مقاول الباطن' : 'P6 SUBCON ENVELOPE');
  const p6Cls = peelMarginActive ? 'svg-success' : 'svg-accent';
  const p6Op = peelMarginActive ? '0.28' : (activeIdx === 6 ? '1' : '0.58');

  if (kind === 'curtain_wall') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Curtain Wall Cross Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · واجهة ستائرية ألومنيوم وزجاج مزدوج' : '2D SECTION · STICK CURTAIN WALL + LOW-E DGU'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([2, 3, 4])}}">
          <rect x="20" y="96" width="98" height="48" fill="currentColor" fill-opacity="0.11" stroke="currentColor" class="svg-ink" stroke-width="1.5"/>
          <path d="M118 112 L162 112 L162 126 L118 126" fill="none" stroke="currentColor" class="svg-accent" stroke-width="2"/>
          <text x="22" y="160" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'بلاطة + زاوية تثبيت' : 'SLAB + HDG BRACKET'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1, 2])}}">
          <rect x="162" y="42" width="44" height="176" fill="none" stroke="currentColor" class="svg-ink" stroke-width="2"/>
          <rect x="206" y="88" width="14" height="84" fill="currentColor" class="svg-accent" fill-opacity="0.52"/>
          <rect x="220" y="42" width="20" height="176" fill="none" stroke="currentColor" class="svg-ink" stroke-width="1.8"/>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1, 5])}}">
          <rect x="224" y="46" width="7" height="168" fill="currentColor" class="svg-amber" fill-opacity="0.55"/>
          <rect x="239" y="46" width="7" height="168" fill="currentColor" class="svg-amber" fill-opacity="0.34"/>
          <line x1="252" y1="130" x2="286" y2="130" stroke="currentColor" class="svg-amber" stroke-width="1.4"/>
          <text x="292" y="134" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'زجاج مزدوج' : 'LOW-E IGU'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="154" y="34" width="100" height="192" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="154" y="246" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'concrete_blinding') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Plain Concrete Blinding Cross Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · خرسانة عادية للنظافة مع عزل رطوبة' : '2D SECTION · PLAIN CONCRETE BLINDING LIFT'}}</text>
        <rect x="24" y="170" width="234" height="36" fill="currentColor" fill-opacity="0.08" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
        <text x="141" y="192" text-anchor="middle" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'تربة إحلال مدموكة' : 'COMPACTED SUBGRADE'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(2)}}" opacity="${{op([1, 2])}}">
          <line x1="48" y1="164" x2="256" y2="164" stroke="currentColor" class="svg-amber" stroke-width="3" stroke-linecap="round"/>
          <line x1="256" y1="164" x2="286" y2="164" stroke="currentColor" class="svg-amber" stroke-width="1.2"/>
          <text x="290" y="167" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'مشمع 200 ميكرون' : '200um PE'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1, 4])}}">
          <rect x="64" y="94" width="186" height="68" fill="currentColor" fill-opacity="0.14" stroke="currentColor" class="svg-ink" stroke-width="1.8"/>
          <polygon points="94,116 104,108 108,122" fill="none" stroke="currentColor" class="svg-muted" stroke-width="1.1"/>
          <polygon points="154,142 166,132 169,146" fill="none" stroke="currentColor" class="svg-muted" stroke-width="1.1"/>
          <polygon points="208,118 218,110 221,124" fill="none" stroke="currentColor" class="svg-muted" stroke-width="1.1"/>
          <circle cx="130" cy="140" r="2.2" fill="currentColor" class="svg-muted"/>
          <circle cx="186" cy="114" r="2.2" fill="currentColor" class="svg-muted"/>
          <line x1="250" y1="128" x2="286" y2="128" stroke="currentColor" class="svg-ink" stroke-width="1.2"/>
          <text x="290" y="131" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-ink">${{isAr ? 'خرسانة عادية' : 'PLAIN MIX'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3])}}">
          <rect x="46" y="90" width="18" height="74" fill="currentColor" class="svg-accent" fill-opacity="0.40" stroke="currentColor" stroke-width="1.5"/>
          <line x1="30" y1="170" x2="46" y2="122" stroke="currentColor" class="svg-accent" stroke-width="2"/>
          <text x="24" y="72" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-accent">${{isAr ? 'شدة الحواف' : 'EDGE FORM'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(4)}}" opacity="${{op([4, 5])}}">
          <line x1="64" y1="86" x2="250" y2="86" stroke="currentColor" class="svg-amber" stroke-width="2" stroke-dasharray="6 3"/>
          <line x1="250" y1="86" x2="286" y2="86" stroke="currentColor" class="svg-amber" stroke-width="1.2"/>
          <text x="290" y="89" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'معالجة 7 أيام' : '7D CURING'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="38" y="78" width="224" height="134" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="38" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'concrete_rc') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Reinforced Concrete Cross Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · خرسانة مسلحة وحديد تسليح وشدات' : '2D SECTION · REINFORCED CONCRETE + REBAR CAGE'}}</text>
        <rect x="26" y="182" width="228" height="22" fill="currentColor" fill-opacity="0.08" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
        <text x="36" y="197" font-family="${{fnt}}" font-size="8.5" fill="currentColor" class="svg-muted">${{isAr ? 'فرشة نظافة + عزل' : 'BLINDING + DPM'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1, 2])}}">
          <rect x="52" y="78" width="194" height="102" fill="currentColor" fill-opacity="0.14" stroke="currentColor" class="svg-ink" stroke-width="1.8"/>
          <line x1="66" y1="98" x2="232" y2="98" stroke="currentColor" class="svg-accent" stroke-width="2.2"/>
          <line x1="66" y1="162" x2="232" y2="162" stroke="currentColor" class="svg-accent" stroke-width="2.2"/>
          <circle cx="80" cy="105" r="3" fill="currentColor" class="svg-amber"/><circle cx="118" cy="105" r="3" fill="currentColor" class="svg-amber"/>
          <circle cx="156" cy="105" r="3" fill="currentColor" class="svg-amber"/><circle cx="194" cy="105" r="3" fill="currentColor" class="svg-amber"/>
          <circle cx="80" cy="155" r="3" fill="currentColor" class="svg-amber"/><circle cx="118" cy="155" r="3" fill="currentColor" class="svg-amber"/>
          <circle cx="156" cy="155" r="3" fill="currentColor" class="svg-amber"/><circle cx="194" cy="155" r="3" fill="currentColor" class="svg-amber"/>
          <line x1="246" y1="102" x2="282" y2="102" stroke="currentColor" class="svg-amber" stroke-width="1.2"/>
          <text x="286" y="105" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'شبكة تسليح' : 'REBAR MESH'}}</text>
          <line x1="246" y1="134" x2="282" y2="134" stroke="currentColor" class="svg-ink" stroke-width="1.2"/>
          <text x="286" y="137" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-ink">${{isAr ? 'خرسانة مسلحة' : 'RC CORE'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3, 4])}}">
          <rect x="34" y="74" width="16" height="108" fill="currentColor" class="svg-accent" fill-opacity="0.34" stroke="currentColor" stroke-width="1.4"/>
          <line x1="20" y1="182" x2="34" y2="112" stroke="currentColor" class="svg-accent" stroke-width="1.8"/>
          <text x="22" y="64" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-accent">${{isAr ? 'شدة ومضخة' : 'FORM &amp; PUMP'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(5)}}" opacity="${{op([4, 5])}}">
          <line x1="246" y1="162" x2="282" y2="162" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
          <text x="286" y="165" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'اختبار ومعالجة' : 'QC &amp; CURING'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="28" y="68" width="228" height="142" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="28" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'steel_civil') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Structural Steel and Civil Cross Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · منشآت معدنية وحفر وسند جوانب' : '2D SECTION · STRUCTURAL STEEL &amp; CIVIL WORKS'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1, 2])}}">
          <polygon points="36,158 178,66 320,158" fill="none" stroke="currentColor" class="svg-ink" stroke-width="2.4"/>
          <line x1="36" y1="158" x2="320" y2="158" stroke="currentColor" class="svg-ink" stroke-width="2.4"/>
          <path d="M96,158 L120,104 L146,158 L178,66 L210,158 L236,104 L260,158" fill="none" stroke="currentColor" class="svg-amber" stroke-width="1.8"/>
          <text x="140" y="54" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'جمالون حديد إنشائي' : 'STEEL TRUSS / SHORING'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(2)}}" opacity="${{op([2])}}">
          <rect x="30" y="158" width="22" height="32" fill="currentColor" class="svg-accent" fill-opacity="0.38" stroke="currentColor" stroke-width="1.4"/>
          <rect x="304" y="158" width="22" height="32" fill="currentColor" class="svg-accent" fill-opacity="0.38" stroke="currentColor" stroke-width="1.4"/>
          <text x="24" y="206" font-family="${{fnt}}" font-size="8.5" fill="currentColor" class="svg-accent">${{isAr ? 'جوايط ولحام' : 'BASEPLATE &amp; BOLTS'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3, 4, 5])}}">
          <line x1="178" y1="158" x2="178" y2="196" stroke="currentColor" class="svg-muted" stroke-width="1.6" stroke-dasharray="4 3"/>
          <text x="186" y="192" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'معدات وونش تركيب' : 'CRANE / PLANT LIFT'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="22" y="42" width="320" height="174" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="26" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'arch_finishes') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Architectural Finishes Assembly">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · طبقات التشطيبات والمباني والعزل' : '2D SECTION · ARCHITECTURAL FINISHES &amp; ENVELOPE'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3, 4])}}">
          <rect x="34" y="174" width="214" height="32" fill="currentColor" fill-opacity="0.10" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
          <text x="44" y="194" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'خرسانة السطح / الأساس' : 'STRUCTURAL SUBSTRATE'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(2)}}" opacity="${{op([2])}}">
          <rect x="34" y="138" width="214" height="34" fill="currentColor" class="svg-accent" fill-opacity="0.18" stroke="currentColor" stroke-width="1.4"/>
          <line x1="248" y1="155" x2="282" y2="155" stroke="currentColor" class="svg-accent" stroke-width="1.2"/>
          <text x="286" y="158" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-accent">${{isAr ? 'مونة / لاصق' : 'BEDDING / STUD'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1])}}">
          <rect x="34" y="84" width="214" height="52" fill="currentColor" class="svg-amber" fill-opacity="0.24" stroke="var(--fg)" stroke-width="1.8"/>
          <line x1="105" y1="84" x2="105" y2="136" stroke="currentColor" class="svg-ink" stroke-width="1.2"/>
          <line x1="177" y1="84" x2="177" y2="136" stroke="currentColor" class="svg-ink" stroke-width="1.2"/>
          <line x1="248" y1="110" x2="282" y2="110" stroke="currentColor" class="svg-amber" stroke-width="1.2"/>
          <text x="286" y="113" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'طبقة التشطيب' : 'FINISH LAYER'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(4)}}" opacity="${{op([4, 5])}}">
          <line x1="34" y1="76" x2="248" y2="76" stroke="currentColor" class="svg-ink" stroke-width="1.8" stroke-dasharray="6 3"/>
          <line x1="248" y1="76" x2="282" y2="76" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
          <text x="286" y="79" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'سقية وفواصل' : 'GROUT / SEAL'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="26" y="66" width="232" height="148" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="28" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'hvac_mech') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Mechanical HVAC Ductwork and Piping Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · مجاري هواء ومواسير تكييف معزولة' : '2D SECTION · INSULATED HVAC DUCT &amp; CHW PLANT'}}</text>
        <rect x="52" y="38" width="186" height="16" fill="currentColor" fill-opacity="0.12" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3, 4])}}">
          <line x1="82" y1="54" x2="82" y2="174" stroke="currentColor" class="svg-ink" stroke-width="1.8"/>
          <line x1="208" y1="54" x2="208" y2="174" stroke="currentColor" class="svg-ink" stroke-width="1.8"/>
          <line x1="72" y1="174" x2="218" y2="174" stroke="currentColor" class="svg-ink" stroke-width="2.4"/>
          <line x1="218" y1="174" x2="246" y2="174" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
          <text x="252" y="177" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'تعليقات وتحميل' : 'TRAPEZE HANGER'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(2)}}" opacity="${{op([2])}}">
          <rect x="90" y="92" width="110" height="74" rx="4" fill="currentColor" class="svg-accent" fill-opacity="0.20" stroke="currentColor" stroke-width="1.6" stroke-dasharray="4 3"/>
          <line x1="200" y1="104" x2="246" y2="104" stroke="currentColor" class="svg-accent" stroke-width="1.2"/>
          <text x="252" y="107" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-accent">${{isAr ? 'عزل حراري' : 'INSULATION'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1])}}">
          <rect x="104" y="106" width="82" height="46" fill="currentColor" class="svg-amber" fill-opacity="0.24" stroke="var(--fg)" stroke-width="2"/>
          <line x1="104" y1="106" x2="186" y2="152" stroke="currentColor" class="svg-amber" stroke-width="1.1"/>
          <line x1="186" y1="106" x2="104" y2="152" stroke="currentColor" class="svg-amber" stroke-width="1.1"/>
          <line x1="186" y1="132" x2="246" y2="132" stroke="currentColor" class="svg-amber" stroke-width="1.3"/>
          <text x="252" y="135" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'مجاري صاج وتبريد' : 'GI DUCT / CHW'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="44" y="62" width="198" height="142" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="44" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'electrical') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Electrical Cable Trench and Switchgear Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · خندق كابلات القوى ولوحات الكهرباء' : '2D SECTION · XLPE CABLE TRENCH &amp; SWITCHGEAR'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3, 4])}}">
          <path d="M44,58 L44,202 L242,202 L242,58" fill="currentColor" fill-opacity="0.06" stroke="currentColor" class="svg-muted" stroke-width="1.6"/>
          <line x1="44" y1="86" x2="242" y2="86" stroke="currentColor" class="svg-accent" stroke-width="2" stroke-dasharray="7 3"/>
          <line x1="242" y1="86" x2="276" y2="86" stroke="currentColor" class="svg-accent" stroke-width="1.2"/>
          <text x="280" y="89" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-accent">${{isAr ? 'شريط تحذير' : 'WARN TAPE'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(2)}}" opacity="${{op([2])}}">
          <rect x="64" y="114" width="158" height="16" fill="currentColor" class="svg-ink" fill-opacity="0.16" stroke="currentColor" stroke-width="1.4"/>
          <line x1="222" y1="122" x2="276" y2="122" stroke="currentColor" class="svg-ink" stroke-width="1.2"/>
          <text x="280" y="125" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-ink">${{isAr ? 'بلاطات حماية' : 'CABLE TILE'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1])}}">
          <rect x="52" y="142" width="182" height="52" fill="currentColor" class="svg-amber" fill-opacity="0.12"/>
          <circle cx="98" cy="168" r="14" fill="currentColor" class="svg-amber" fill-opacity="0.34" stroke="currentColor" stroke-width="2"/>
          <circle cx="98" cy="168" r="6" fill="currentColor" class="svg-accent"/>
          <circle cx="143" cy="168" r="14" fill="currentColor" class="svg-amber" fill-opacity="0.34" stroke="currentColor" stroke-width="2"/>
          <circle cx="143" cy="168" r="6" fill="currentColor" class="svg-accent"/>
          <circle cx="188" cy="168" r="14" fill="currentColor" class="svg-amber" fill-opacity="0.34" stroke="currentColor" stroke-width="2"/>
          <circle cx="188" cy="168" r="6" fill="currentColor" class="svg-accent"/>
          <line x1="202" y1="168" x2="276" y2="168" stroke="currentColor" class="svg-amber" stroke-width="1.3"/>
          <text x="280" y="171" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'كابلات قوى معزولة' : 'XLPE / BUS'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="34" y="52" width="218" height="160" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="34" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'plumbing_ff') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Plumbing and Fire Fighting Riser Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · مواسير التغذية والصرف وإطفاء الحريق' : '2D SECTION · PLUMBING &amp; UL/FM FIRE PROTECTION'}}</text>
        <rect x="58" y="38" width="174" height="16" fill="currentColor" fill-opacity="0.12" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3, 4])}}">
          <line x1="145" y1="54" x2="145" y2="86" stroke="currentColor" class="svg-ink" stroke-width="2"/>
          <path d="M92,146 A53,53 0 0 0 198,146" fill="none" stroke="currentColor" class="svg-ink" stroke-width="2"/>
          <text x="206" y="182" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'أفيز وتعليق' : 'CLEVIS HANGER'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(2)}}" opacity="${{op([2])}}">
          <circle cx="145" cy="140" r="46" fill="currentColor" class="svg-accent" fill-opacity="0.18" stroke="currentColor" stroke-width="1.6" stroke-dasharray="4 3"/>
          <line x1="186" y1="112" x2="246" y2="112" stroke="currentColor" class="svg-accent" stroke-width="1.2"/>
          <text x="252" y="115" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-accent">${{isAr ? 'قطع ولحام' : 'FITTINGS / VALVES'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1])}}">
          <circle cx="145" cy="140" r="30" fill="currentColor" class="svg-amber" fill-opacity="0.30" stroke="currentColor" stroke-width="2.2"/>
          <circle cx="145" cy="140" r="19" fill="none" stroke="currentColor" class="svg-ink" stroke-width="1.4"/>
          <line x1="175" y1="140" x2="246" y2="140" stroke="currentColor" class="svg-amber" stroke-width="1.4"/>
          <text x="252" y="143" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-amber">${{isAr ? 'ماسورة رئيسية' : 'RISER / HEADER'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="64" y="64" width="164" height="142" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="64" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  if (kind === 'infrastructure') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Road Pavement and Infrastructure Cross Section">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · طبقات الرصف والطرق والبنية التحتية' : '2D SECTION · ROAD PAVEMENT &amp; INFRASTRUCTURE'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(1)}}" opacity="${{op([1])}}">
          <rect x="44" y="72" width="206" height="30" fill="currentColor" class="svg-ink" fill-opacity="0.28" stroke="currentColor" stroke-width="1.8"/>
          <line x1="250" y1="87" x2="282" y2="87" stroke="currentColor" class="svg-ink" stroke-width="1.2"/>
          <text x="286" y="90" font-family="${{fnt}}" font-size="9.5" fill="currentColor" class="svg-ink">${{isAr ? 'أسفلت / إنترلوك' : 'WEARING LAYER'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(2)}}" opacity="${{op([2])}}">
          <line x1="44" y1="106" x2="250" y2="106" stroke="currentColor" class="svg-accent" stroke-width="3"/>
          <rect x="44" y="110" width="206" height="40" fill="currentColor" class="svg-amber" fill-opacity="0.20" stroke="currentColor" stroke-width="1.4"/>
          <line x1="250" y1="130" x2="282" y2="130" stroke="currentColor" class="svg-amber" stroke-width="1.2"/>
          <text x="286" y="133" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-amber">${{isAr ? 'طبقة أساس وتشريب' : 'BASE / BEDDING'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(3)}}" opacity="${{op([3, 4, 5])}}">
          <rect x="26" y="64" width="18" height="72" fill="currentColor" class="svg-accent" fill-opacity="0.40" stroke="currentColor" stroke-width="1.5"/>
          <rect x="44" y="152" width="206" height="48" fill="currentColor" fill-opacity="0.08" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
          <line x1="250" y1="176" x2="282" y2="176" stroke="currentColor" class="svg-muted" stroke-width="1.2"/>
          <text x="286" y="179" font-family="${{fnt}}" font-size="9" fill="currentColor" class="svg-muted">${{isAr ? 'فرشة مدموكة' : 'SUBGRADE / QC'}}</text>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" opacity="${{p6Op}}">
          <rect x="20" y="56" width="238" height="154" rx="6" fill="none" stroke="currentColor" class="${{p6Cls}}" stroke-width="1.5" stroke-dasharray="5 3"/>
          <text x="24" y="242" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{p6Cls}}">${{p6Txt}}</text>
        </g>
      </svg>
    `;
  }}

  const radii = [28, 44, 60, 76, 90, 104];
  const shown = layers.slice(0, 6);
  const rings = shown.slice().reverse().map((lay, revIdx) => {{
    const idx = shown.length - 1 - revIdx;
    const r = radii[Math.min(idx, radii.length - 1)];
    const on = lay.idx === activeIdx;
    return `<circle class="svg-hit ${{on ? 'svg-accent' : 'svg-ink'}}" data-select-layer="${{lay.idx}}" cx="146" cy="132" r="${{r}}" fill="none" stroke="currentColor" stroke-width="${{on ? 2.2 : 1.1}}" opacity="${{on ? '1' : '0.45'}}"/>`;
  }}).join('');
  const labels = shown.map((lay, idx) => {{
    const y = 52 + idx * 32;
    const on = lay.idx === activeIdx;
    return `<g class="svg-hit" data-select-layer="${{lay.idx}}"><text x="268" y="${{y}}" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{on ? 'svg-accent' : 'svg-muted'}}">${{escHtml(lay.code)}}</text></g>`;
  }}).join('');
  return `
    <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="2D Concentric Cost Anatomy">
      <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مقطع ثنائي الأبعاد · تشريح دوائر التكلفة' : '2D SECTION · CONCENTRIC COST ANATOMY'}}</text>
      ${{rings}}
      <circle cx="146" cy="132" r="5" fill="currentColor" class="svg-accent"/>
      ${{labels}}
    </svg>
  `;
}}

function render3DCutawaySvg(kind, layers, activeIdx) {{
  const pick = (p) => (layers.some((l) => l.idx === p) ? p : (layers[0] ? layers[0].idx : 1));
  const isAr = uiLang === 'ar';
  const fnt = isAr ? 'Thmanyah Sans, system-ui, sans-serif' : 'JetBrains Mono, monospace';
  const footerTxt = peelMarginActive
    ? (isAr ? 'منظور التنفيذ الذاتي / فصل هامش الباطن' : 'IN-HOUSE / P6 PEELED VIEW')
    : (isAr ? 'المنظور الكامل لطبقات التكلفة' : 'FULL BUILD-UP LAYERS');
  const footerCls = peelMarginActive ? 'svg-success' : 'svg-accent';

  if (kind === 'curtain_wall') {{
    return `
      <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;" role="img" aria-label="3D Isometric Curtain Wall Cutaway">
        <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{isAr ? 'مجسم ثلاثي الأبعاد · قطاع واجهة ستائرية أيزومتريك' : '3D ISOMETRIC CUTAWAY · CURTAIN WALL'}}</text>
        <g class="svg-hit" data-select-layer="${{pick(1)}}">
          <polygon points="85,185 215,232 215,72 85,35" fill="currentColor" class="svg-amber" fill-opacity="0.18" stroke="currentColor" stroke-width="1.6"/>
          <polygon points="215,232 325,182 325,38 215,72" fill="currentColor" class="svg-amber" fill-opacity="0.28" stroke="currentColor" stroke-width="1.6"/>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(2)}}">
          <line x1="85" y1="110" x2="215" y2="152" stroke="currentColor" class="svg-ink" stroke-width="2"/>
          <line x1="215" y1="152" x2="325" y2="110" stroke="currentColor" class="svg-ink" stroke-width="2"/>
          <line x1="150" y1="53" x2="150" y2="208" stroke="currentColor" class="svg-accent" stroke-width="2"/>
          <line x1="270" y1="55" x2="270" y2="207" stroke="currentColor" class="svg-accent" stroke-width="2"/>
        </g>
        <g class="svg-hit" data-select-layer="${{pick(6)}}" style="${{peelMarginActive ? 'transform:translate(10px,-12px);opacity:0.42;' : ''}}">
          <polygon points="85,35 215,72 325,38 195,12" fill="none" stroke="currentColor" class="${{footerCls}}" stroke-width="1.4" stroke-dasharray="5 3"/>
        </g>
        <text x="64" y="248" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{footerCls}}">${{footerTxt}}</text>
      </svg>
    `;
  }}

  const kindHdr = {{
    concrete_blinding: isAr ? 'مجسم ثلاثي الأبعاد · طبقات خرسانة النظافة' : '3D ISOMETRIC · BLINDING LAYERS',
    concrete_rc: isAr ? 'مجسم ثلاثي الأبعاد · طبقات الخرسانة المسلحة' : '3D ISOMETRIC · RC STRUCTURAL LAYERS',
    steel_civil: isAr ? 'مجسم ثلاثي الأبعاد · طبقات المنشآت المعدنية' : '3D ISOMETRIC · STEEL &amp; CIVIL LAYERS',
    arch_finishes: isAr ? 'مجسم ثلاثي الأبعاد · طبقات التشطيبات المعمارية' : '3D ISOMETRIC · ARCHITECTURAL FINISHES',
    hvac_mech: isAr ? 'مجسم ثلاثي الأبعاد · طبقات التكييف والميكانيكا' : '3D ISOMETRIC · HVAC &amp; MECHANICAL',
    electrical: isAr ? 'مجسم ثلاثي الأبعاد · طبقات الكهرباء والكابلات' : '3D ISOMETRIC · ELECTRICAL SYSTEMS',
    plumbing_ff: isAr ? 'مجسم ثلاثي الأبعاد · طبقات الصحي والحريق' : '3D ISOMETRIC · PLUMBING &amp; FIRE',
    infrastructure: isAr ? 'مجسم ثلاثي الأبعاد · طبقات الطرق والبنية التحتية' : '3D ISOMETRIC · ROAD &amp; INFRASTRUCTURE',
  }}[kind] || (isAr ? 'مجسم ثلاثي الأبعاد · طبقات بناء السعر' : '3D ISOMETRIC CUTAWAY LAYERS');

  const shown = layers.slice(0, 6);
  const stepY = shown.length <= 4 ? 38 : 30;
  const baseY = 212;
  const slabs = shown.map((lay, idx) => {{
    const y = baseY - idx * stepY;
    const on = lay.idx === activeIdx;
    const peeled = Boolean(lay.isSubconLayer && peelMarginActive);
    const lift = peeled ? -14 : (on ? -6 : 0);
    const cls = peeled ? 'svg-success' : (on ? 'svg-accent' : (idx === 0 ? 'svg-amber' : 'svg-ink'));
    return `
      <g class="svg-hit" data-select-layer="${{lay.idx}}" style="transform:translateY(${{lift}}px);opacity:${{peeled ? 0.35 : (on ? 1 : 0.72)}};">
        <polygon points="150,${{y - 24}} 246,${{y}} 150,${{y + 24}} 54,${{y}}" fill="currentColor" class="${{cls}}" fill-opacity="${{on ? 0.24 : 0.12}}" stroke="currentColor" stroke-width="${{on ? 1.8 : 1.1}}" ${{peeled ? 'stroke-dasharray="4 3"' : ''}}/>
        <line x1="252" y1="${{y}}" x2="278" y2="${{y}}" stroke="currentColor" class="${{on ? 'svg-accent' : 'svg-muted'}}" stroke-width="1.1"/>
        <text x="284" y="${{y + 3}}" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{peeled ? 'svg-success' : (on ? 'svg-accent' : 'svg-muted')}}">${{escHtml(lay.code)}}</text>
      </g>
    `;
  }}).join('');
  return `
    <svg viewBox="0 0 380 260" style="width:100%;max-width:360px;height:auto;display:block;overflow:visible;" role="img" aria-label="3D Isometric Layer Cutaway">
      <text x="12" y="20" font-family="${{fnt}}" font-size="10" fill="currentColor" class="svg-muted">${{kindHdr}}</text>
      ${{slabs}}
      <text x="54" y="250" font-family="${{fnt}}" font-size="10" fill="currentColor" class="${{footerCls}}">${{footerTxt}}</text>
    </svg>
  `;
}}

function updateIndicators() {{
  if (typeof document === 'undefined') return;
  const sync = (listId, indId, selector) => {{
    const list = document.getElementById(listId);
    const ind = document.getElementById(indId);
    if (!list || !ind || list.style.display === 'none') return;
    const el = list.querySelector(selector);
    if (!el) return;
    const lr = list.getBoundingClientRect();
    const tr = el.getBoundingClientRect();
    if (lr.width === 0 || tr.width === 0) return;
    const offsetX = Math.round(tr.left - lr.left - (list.clientLeft || 0));
    ind.style.transform = `translateX(${{offsetX}}px)`;
    ind.style.width = `${{Math.round(tr.width)}}px`;
  }};
  sync('diag-tablist', 'diag-tab-indicator', '.seg-btn.active');
  sync('site-preset-group', 'burden-tab-indicator', '.seg-btn.active');
  sync('range-tablist', 'range-tab-indicator', '.seg-btn.active');
}}

function renderVisualStage(res) {{
  if (typeof document === 'undefined') return;
  const diagWell = document.getElementById('diagram-well');
  const donutWell = document.getElementById('donut-well');
  const inspTitle = document.getElementById('inspector-title');
  const inspTotal = document.getElementById('inspector-total');
  const inspItems = document.getElementById('inspector-items');
  const peelNote = document.getElementById('peel-status-note');
  const pillarStrip = document.getElementById('pillar-cards');
  if (!diagWell || !donutWell) return;

  const t = I18N[uiLang] || I18N.en;
  const isAr = uiLang === 'ar';
  const proj = state.project || {{}};
  const cur = String(proj.target_currency || '');
  const unit = String(proj.item_unit || 'unit');
  const engUnit = String(proj.engineering_unit || unit);
  const engFactor = Number(proj.engineering_to_boq_factor || 1);
  const hasConv = Math.abs(engFactor - 1) > 1e-9;
  const boqRateDisp = fmtRateUnit(cur, unit, uiLang);
  const engRateDisp = fmtRateUnit(cur, engUnit, uiLang);

  const layers = buildVisualLayers(res);
  if (layers.length === 0) {{
    diagWell.innerHTML = '';
    donutWell.innerHTML = '';
    return;
  }}
  if (!layers.some((l) => l.idx === activeLayerIdx)) {{
    activeLayerIdx = layers[0].idx;
  }}

  const peelTotalBoq = getTotalPeelBoq(layers);
  const displayNet = computeDisplayNet(res, peelMarginActive, layers);
  const activeLayer = layers.find((l) => l.idx === activeLayerIdx) || layers[0];
  const assemblyKind = detectAssemblyKind(proj, state.stages);

  document.querySelectorAll('[data-viz-mode]').forEach((b) => {{
    const on = b.getAttribute('data-viz-mode') === vizMode;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  }});

  const peelBtn = document.getElementById('btn-peel-margin');
  const peelLbl = document.getElementById('peel-label');
  if (peelBtn && peelLbl) {{
    if (peelTotalBoq > 0 || res.liveExecCmp) {{
      peelBtn.style.display = 'inline-flex';
      peelBtn.setAttribute('aria-pressed', peelMarginActive ? 'true' : 'false');
      peelLbl.textContent = peelMarginActive ? t.peelOn : t.peelOff;
    }} else {{
      peelBtn.style.display = 'none';
    }}
  }}

  // 1. Diagram Well (2D Architectural Section or 3D Isometric Cutaway)
  diagWell.innerHTML = vizMode === '2d'
    ? renderAssemblySection2D(assemblyKind, layers, activeLayer.idx)
    : render3DCutawaySvg(assemblyKind, layers, activeLayer.idx);

  // 2. Concentric Cost Ring Donut (Approved #02 Warm Terracotta & Stone Palette)
  const colors = ['#D97757', '#C45C3A', '#9E9890', '#78716C', '#B57A50', '#E59A5E'];
  const r = 64;
  const c = 2 * Math.PI * r;
  let offset = 0;
  const segs = layers.map((lay, idx) => {{
    const layPeelBoq = peelMarginActive ? Number(lay.peelAmountBoq || 0) : 0;
    const val = Math.max(0, round2(lay.amountBoq - layPeelBoq));
    const pct = displayNet > 0 ? val / displayNet : 0;
    const len = pct * c;
    const dash = `${{len.toFixed(2)}} ${{(c - len).toFixed(2)}}`;
    const isAct = lay.idx === activeLayer.idx;
    const seg = `<circle class="svg-hit" data-select-layer="${{lay.idx}}" cx="88" cy="88" r="${{r}}" fill="none" stroke="${{colors[idx % colors.length]}}" stroke-width="${{isAct ? 18 : 13}}" stroke-dasharray="${{dash}}" stroke-dashoffset="${{(-offset).toFixed(2)}}"/>`;
    offset += len;
    return seg;
  }}).join('');

  donutWell.innerHTML = `
    <svg viewBox="0 0 176 176" style="width:176px;height:176px;display:block;transform:rotate(-90deg);" role="img" aria-label="Cost pillar ring">
      <circle cx="88" cy="88" r="${{r}}" fill="none" stroke="currentColor" stroke-opacity="0.08" stroke-width="13"/>
      ${{segs}}
    </svg>
  `;
  if (peelNote) {{
    peelNote.className = `peel-note mono${{peelMarginActive ? ' active' : ''}}`;
    peelNote.textContent = peelMarginActive && peelTotalBoq > 0
      ? `${{t.peelNoteOn}} (-${{fmt(peelTotalBoq)}} ${{boqRateDisp}})`
      : t.peelNoteOff;
  }}

  // 3. Active Pillar Inspector
  const actPeelBoq = peelMarginActive ? Number(activeLayer.peelAmountBoq || 0) : 0;
  const actPeelWork = peelMarginActive ? Number(activeLayer.peelAmountWork || 0) : 0;
  const actValBoq = Math.max(0, round2(activeLayer.amountBoq - actPeelBoq));
  const actValWork = Math.max(0, round2(activeLayer.amountWork - actPeelWork));
  const actFullyPeeled = peelMarginActive && actPeelBoq > 0 && actValBoq === 0;
  if (inspTitle) {{
    inspTitle.textContent = `${{activeLayer.code}} · ${{isAr ? activeLayer.titleAr : activeLayer.titleEn}}`;
  }}
  if (inspTotal) {{
    inspTotal.innerHTML = hasConv
      ? `<div><bdi dir="ltr">${{fmt(actValBoq)}}</bdi> ${{escHtml(boqRateDisp)}}</div><div style="font-size:11px;color:var(--fg-muted);"><bdi dir="ltr">${{fmt(actValWork)}}</bdi> ${{escHtml(engRateDisp)}}</div>`
      : `<bdi dir="ltr">${{fmt(actValBoq)}}</bdi> ${{escHtml(boqRateDisp)}}`;
  }}
  if (inspItems) {{
    inspItems.innerHTML = (activeLayer.topItems || []).map((it) => {{
      const peelThisItem = peelMarginActive && activeLayer.isSubconLayer && it.kind !== 'non_rec_tax' && (actFullyPeeled || activeLayer.code === 'P6');
      const v = peelThisItem ? 0 : it.amountBoq;
      return `
        <div class="inspector-row">
          <span class="inspector-row-name" dir="auto">${{escHtml(isAr ? it.titleAr : it.titleEn)}}</span>
          <span class="inspector-row-val mono" dir="ltr">${{fmt(v)}}</span>
        </div>
      `;
    }}).join('');
  }}

  // 4. Bottom 6-Pillar Hairline Strip
  if (pillarStrip) {{
    pillarStrip.style.display = 'grid';
    pillarStrip.innerHTML = layers.map((lay) => {{
      const layPeelBoq = peelMarginActive ? Number(lay.peelAmountBoq || 0) : 0;
      const layPeelWork = peelMarginActive ? Number(lay.peelAmountWork || 0) : 0;
      const valBoq = Math.max(0, round2(lay.amountBoq - layPeelBoq));
      const valWork = Math.max(0, round2(lay.amountWork - layPeelWork));
      const pct = displayNet > 0 ? (valBoq / displayNet) * 100 : 0;
      const isAct = lay.idx === activeLayer.idx;
      const isPeeled = peelMarginActive && layPeelBoq > 0 && valBoq === 0;
      const engULbl = escHtml(fmtUnit(engUnit, uiLang));
      const subUnitHtml = hasConv
        ? (isAr
            ? `<div class="pillar-cell-sub mono"><bdi dir="ltr">${{fmt(valWork)}}</bdi> لكل ${{engULbl}}</div>`
            : `<div class="pillar-cell-sub mono"><bdi dir="ltr">${{fmt(valWork)}} / ${{engULbl}}</bdi></div>`)
        : '';
      return `
        <button type="button" class="pillar-cell${{isAct ? ' active' : ''}}${{isPeeled ? ' peeled' : ''}}" data-pillar-card="${{lay.idx}}">
          <div class="pillar-cell-top mono">
            <span class="pillar-cell-code">${{escHtml(lay.code)}}</span>
            <span>${{pct.toFixed(2)}}%</span>
          </div>
          <div class="pillar-cell-val mono" dir="ltr">${{fmt(valBoq)}}</div>
          ${{subUnitHtml}}
          <div class="pillar-cell-name">${{escHtml(isAr ? lay.titleAr : lay.titleEn)}}</div>
        </button>
      `;
    }}).join('');
    pillarStrip.querySelectorAll('[data-pillar-card]').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        activeLayerIdx = Number(btn.getAttribute('data-pillar-card'));
        renderVisualStage(res);
      }});
    }});
  }}

  [diagWell, donutWell].forEach((host) => {{
    host.querySelectorAll('[data-select-layer]').forEach((el) => {{
      el.addEventListener('click', () => {{
        const idx = Number(el.getAttribute('data-select-layer'));
        if (Number.isFinite(idx) && idx !== activeLayerIdx) {{
          activeLayerIdx = idx;
          renderVisualStage(res);
        }}
      }});
    }});
  }});

  if (typeof requestAnimationFrame !== 'undefined') {{
    requestAnimationFrame(updateIndicators);
  }}
}}

let lastComputedRes = null;

function renderAll() {{
  if (typeof document === 'undefined') return;
  const t = I18N[uiLang] || I18N.en;
  const isAr = uiLang === 'ar';
  document.documentElement.lang = isAr ? 'ar' : 'en';
  document.documentElement.dir = isAr ? 'rtl' : 'ltr';

  document.getElementById('lbl-brand-tag').textContent = t.brandTag;
  document.getElementById('lbl-print-pdf').textContent = t.printPdf;
  document.getElementById('lang-toggle-label').textContent = isAr ? 'EN' : 'AR';

  const setTip = (id, label) => {{
    const el = document.getElementById(id);
    if (el) {{ el.setAttribute('aria-label', label); el.setAttribute('title', label); }}
  }};
  setTip('lang-toggle-btn', t.switchLang);
  setTip('theme-toggle-btn', t.toggleTheme);
  setTip('btn-reset', t.reset);

  document.getElementById('btn-viz-2d').textContent = t.viz2d;
  document.getElementById('btn-viz-3d').textContent = t.viz3d;
  document.getElementById('sec1-title').textContent = t.sec1Title;
  document.getElementById('sec1-sub').textContent = t.sec1Sub;
  document.getElementById('btn-rng-low').textContent = t.rngLow;
  document.getElementById('btn-rng-mean').textContent = t.rngMean;
  document.getElementById('btn-rng-high').textContent = t.rngHigh;
  document.getElementById('sec2-title').textContent = t.sec2Title;

  const ftrAttrEl = document.getElementById('ftr-attr');
  if (ftrAttrEl) {{
    ftrAttrEl.innerHTML = `${{escHtml(t.ftrAttrPrefix)}}<a class="ftr-link" dir="ltr" href="{website_url_clean}" target="_blank" rel="noopener noreferrer">{website_host_clean}</a>`;
  }}
  document.getElementById('ftr-note').textContent = t.ftrNote;

  document.querySelectorAll('[data-range-btn]').forEach((b) => {{
    const on = b.getAttribute('data-range-btn') === rangeMode;
    b.classList.toggle('active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  }});

  const proj = state.project || {{}};
  const cur = String(proj.target_currency || '');
  const unit = String(proj.item_unit || 'unit');
  const engUnit = String(proj.engineering_unit || unit);
  const engFactor = Number(proj.engineering_to_boq_factor || 1);
  const hasConv = Math.abs(engFactor - 1) > 1e-9;
  const workUnit = hasConv ? engUnit : unit;

  const curDisp = fmtCurrency(cur, uiLang);
  const unitDisp = fmtUnit(unit, uiLang);
  const engUnitDisp = fmtUnit(engUnit, uiLang);
  const boqRateDisp = fmtRateUnit(cur, unit, uiLang);
  const engRateDisp = fmtRateUnit(cur, engUnit, uiLang);
  const workRateDisp = fmtRateUnit(cur, workUnit, uiLang);

  const hdrEl = document.getElementById('hdr-title');
  if (hdrEl && proj.item_name) {{
    hdrEl.textContent = isAr ? sanitizeRtlText(proj.item_name) : String(proj.item_name);
  }}

  const res = computeGraphState(state);
  lastComputedRes = res;

  const layers = buildVisualLayers(res);
  const curDec = getCurDec(proj);
  const peelTotalBoq = getTotalPeelBoq(layers);
  const displayNet = computeDisplayNet(res, peelMarginActive, layers);
  const engFactorExact = proj.engineering_to_boq_factor_exact != null ? proj.engineering_to_boq_factor_exact : (proj.engineering_to_boq_factor || 1);
  const isPeeled = peelMarginActive && peelTotalBoq > 0;
  const displayEng = isPeeled
    ? (hasConv ? scaledToNumDec(divScaled(displayNet, engFactorExact), curDec) : round2(displayNet, curDec))
    : res.netEngRate;
  const displayTotal = isPeeled
    ? scaledToNumDec(mulScaled(displayNet, res.liveQty), curDec)
    : res.totalProjectNet;

  const rawRecTax = res.totalRecTax;
  const effVatRatio = res.runningNet > 0 ? (rawRecTax / res.runningNet) : 0;
  const displayRecTax = (peelMarginActive && peelTotalBoq > 0) ? round2(displayNet * effVatRatio) : rawRecTax;
  const displayGross = round2(displayNet + displayRecTax);

  const vg = state.verification_gate || {{}};
  const gateOk = vg.strict_all_passed !== false && vg.passed !== false;
  const kickerEl = document.getElementById('hero-kicker');
  if (kickerEl) {{
    const clsTxt = isAr ? `AACE ${{res.aaceClass.replace('Class ', 'الفئة ')}}` : `AACE ${{res.aaceClass}}`;
    kickerEl.textContent = `${{t.kickerPrefix}} · ${{clsTxt}} · ${{gateOk ? t.gatePass : t.gateReview}}`;
  }}
  const ftrAace = document.getElementById('ftr-aace');
  if (ftrAace) {{
    ftrAace.textContent = `AACE ${{res.aaceClass}}`;
  }}

  document.getElementById('hdr-meta').innerHTML = `
    <span class="meta-pair"><span class="meta-lbl">${{escHtml(t.role)}}</span> <span>${{escHtml(proj.asker_role || 'Main Contractor')}}</span></span>
    <span class="meta-pair"><span class="meta-lbl">${{escHtml(t.location)}}</span> <span>${{escHtml(proj.location || '-')}}</span></span>
    <span class="meta-pair">
      <label for="inp-boq-qty" class="meta-lbl">${{escHtml(t.boqQty)}}</label>
      <input id="inp-boq-qty" class="num-in sm" type="number" step="any" min="0.0001" value="${{escHtml(String(res.liveQty))}}"/>
      <span class="mono" style="font-size:12px;">${{escHtml(unitDisp)}}</span>
    </span>
    <span class="meta-pair"><span class="meta-lbl">${{escHtml(t.date)}}</span> <bdi dir="ltr" class="mono" style="font-size:12px;">${{escHtml(proj.analysis_date || '-')}}</bdi></span>
  `;

  const specEl = document.getElementById('hdr-spec');
  if (proj.specification_summary) {{
    specEl.style.display = 'block';
    const specTxt = isAr ? sanitizeRtlText(proj.specification_summary) : String(proj.specification_summary);
    specEl.setAttribute('dir', /[\\u0600-\\u06FF]/.test(specTxt) ? 'rtl' : 'ltr');
    specEl.textContent = specTxt;
  }} else {{
    specEl.style.display = 'none';
  }}

  // Open Hairline 4-KPI Strip
  const kpi1Sub = hasConv
    ? (isAr
        ? `<bdi dir="ltr">${{fmt(displayEng)}}</bdi> ${{escHtml(engRateDisp)}} · كل <bdi dir="ltr">1</bdi> ${{escHtml(unitDisp)}} = <bdi dir="ltr">${{fmtFlex(engFactor)}}</bdi> ${{escHtml(engUnitDisp)}}`
        : `<bdi dir="ltr">${{fmt(displayEng)}}</bdi> ${{escHtml(engRateDisp)}} · <bdi dir="ltr">1 ${{escHtml(unitDisp)}} = ${{fmtFlex(engFactor)}} ${{escHtml(engUnitDisp)}}</bdi>`)
    : escHtml(t.netBoqSub);

  const mr = state.market_reconciliation;
  const kpi2Sub = mr
    ? `${{escHtml(t.envelopeLbl)}} <bdi dir="ltr" class="mono">${{fmtFlex(mr.market_low)}} - ${{fmtFlex(mr.market_high)}}</bdi> ${{escHtml(boqRateDisp)}}`
    : `<bdi dir="ltr" class="mono">${{fmt(res.lowRate)}} - ${{fmt(res.highRate)}}</bdi> ${{escHtml(boqRateDisp)}}`;

  let kpi4Html = '';
  if (res.liveExecCmp) {{
    const ec = res.liveExecCmp;
    const isSav = ec.savBoq >= 0;
    kpi4Html = `
      <div class="kpi-cell">
        <span class="kpi-lbl">${{escHtml(isSav ? t.inhouseKpi : t.inhouseKpiPrem)}}</span>
        <span class="kpi-big${{isSav ? ' saving' : ''}}"><bdi dir="ltr">${{isSav ? '-' : '+'}}${{fmtFlex(Math.abs(ec.savPct))}}%</bdi></span>
        <span class="kpi-sub"><bdi dir="ltr" class="mono">${{fmt(Math.abs(ec.savTot))}}</bdi> ${{escHtml(curDisp)}} · <bdi dir="ltr" class="mono">${{fmt(ec.inhBoq)}}</bdi> ${{escHtml(boqRateDisp)}}</span>
      </div>
    `;
  }} else if (hasConv) {{
    kpi4Html = `
      <div class="kpi-cell">
        <span class="kpi-lbl">${{escHtml(t.netEng)}}</span>
        <span class="kpi-big"><bdi dir="ltr">${{fmt(displayEng)}}</bdi> <span class="kpi-unit-sm">${{escHtml(engRateDisp)}}</span></span>
        <span class="kpi-sub">${{escHtml(t.netBoqSub)}}</span>
      </div>
    `;
  }} else {{
    kpi4Html = `
      <div class="kpi-cell">
        <span class="kpi-lbl">${{escHtml(t.marginsKpi)}}</span>
        <span class="kpi-mid"><bdi dir="ltr">${{fmt(res.totalMargins)}}</bdi> ${{escHtml(boqRateDisp)}}</span>
        <span class="kpi-sub"><bdi dir="ltr" class="mono">${{res.runningNet > 0 ? fmtFlex(Math.round((res.totalMargins / res.runningNet) * 1000) / 10) : '0'}}%</bdi></span>
      </div>
    `;
  }}

  document.getElementById('summary-cards').innerHTML = `
    <div class="kpi-cell">
      <span class="kpi-lbl">${{escHtml(t.netBoq)}}</span>
      <span class="kpi-big"><bdi dir="ltr">${{fmt(displayNet)}}</bdi> <span class="kpi-unit-sm">${{escHtml(boqRateDisp)}}</span></span>
      <span class="kpi-sub">${{kpi1Sub}}</span>
    </div>
    <div class="kpi-cell">
      <span class="kpi-lbl">${{escHtml(t.totalProj)}} (<bdi dir="ltr">${{fmtFlex(res.liveQty)}}</bdi> ${{escHtml(unitDisp)}})</span>
      <span class="kpi-mid"><bdi dir="ltr">${{fmt(displayTotal)}}</bdi> ${{escHtml(curDisp)}}</span>
      <span class="kpi-sub">${{kpi2Sub}}</span>
    </div>
    <div class="kpi-cell">
      <span class="kpi-lbl">${{escHtml(t.recVat)}}</span>
      <span class="kpi-mid"><bdi dir="ltr">${{fmt(displayRecTax)}}</bdi> ${{escHtml(boqRateDisp)}}</span>
      <span class="kpi-sub">${{displayRecTax > 0 ? `${{escHtml(t.cashOutlay)}} <bdi dir="ltr" class="mono">${{fmt(displayGross)}}</bdi> ${{escHtml(boqRateDisp)}}` : escHtml(t.noRecVat)}}</span>
    </div>
    ${{kpi4Html}}
  `;

  renderVisualStage(res);

  // Site-Type Preset Controls
  const hasBurdenControls = (state.stages || []).some((st) =>
    (st.components || []).some((c) => c.buildup && (c.buildup.type === 'worker_allowance' || c.buildup.type === 'overtime_shift'))
  );
  const siteGrp = document.getElementById('site-preset-group');
  if (siteGrp) {{
    siteGrp.style.display = hasBurdenControls ? 'inline-flex' : 'none';
    const bRem = document.getElementById('btn-site-remote');
    const bIn = document.getElementById('btn-site-incity');
    const bUrb = document.getElementById('btn-site-urban');
    if (bRem) bRem.textContent = t.siteRemote;
    if (bIn) bIn.textContent = t.siteInCity;
    if (bUrb) bUrb.textContent = t.siteUrban;
    document.querySelectorAll('[data-site-preset]').forEach((b) => {{
      const on = b.getAttribute('data-site-preset') === sitePreset;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    }});
  }}

  // Open Hairline 2-Column Decision Panel
  const decEl = document.getElementById('decision-panel');
  if (decEl) {{
    let leftHtml = '';
    let rightHtml = '';
    if (res.liveExecCmp) {{
      const ec = res.liveExecCmp;
      const insPctDisp = Math.round(ec.insPct * 10000) / 100;
      const isSaving = ec.savBoq >= 0;
      const maxVal = Math.max(ec.subBoq, ec.inhBoq, 1);
      const subW = (ec.subBoq / maxVal) * 100;
      const inhW = (ec.inhBoq / maxVal) * 100;
      leftHtml = `
        <div class="decision-col" id="exec-cmp-card">
          <div class="decision-head">
            <h2 class="section-h2-sm">${{escHtml(t.execTitle)}}</h2>
            <label class="meta-pair" style="font-size:12px;color:var(--fg-muted);">
              <span>${{escHtml(t.execInsLbl)}}</span>
              <span class="mono" dir="ltr" style="display:inline-flex;align-items:center;gap:2px;"><input class="num-in xs" type="number" step="any" min="0" max="100" data-edit="inhouse-ins-pct" value="${{escHtml(String(insPctDisp))}}"/><span>%</span></span>
            </label>
          </div>
          <div class="exec-bars">
            <div class="exec-item">
              <div class="exec-item-head">
                <span style="font-weight:500;">${{escHtml(t.execSubLbl)}}</span>
                <span class="mono"><bdi dir="ltr">${{fmt(ec.subBoq)}}</bdi> ${{escHtml(boqRateDisp)}}</span>
              </div>
              <div class="exec-bar-track"><div class="exec-bar-fill" style="width:${{subW.toFixed(1)}}%;background:var(--fg-muted);"></div></div>
            </div>
            <div class="exec-item">
              <div class="exec-item-head">
                <span style="font-weight:500;">${{escHtml(t.execInhLbl)}}</span>
                <span class="mono" style="color:var(--accent);"><bdi dir="ltr">${{fmt(ec.inhBoq)}}</bdi> ${{escHtml(boqRateDisp)}}</span>
              </div>
              <div class="exec-bar-track"><div class="exec-bar-fill" style="width:${{inhW.toFixed(1)}}%;background:var(--primary);"></div></div>
            </div>
            <div class="exec-foot">
              <span style="color:var(--fg-muted);">${{escHtml(isSaving ? t.execSavLbl : t.execPremLbl)}}</span>
              <span class="mono" style="color:${{isSaving ? 'var(--success-ink)' : 'var(--accent)'}};"><bdi dir="ltr">${{fmt(Math.abs(ec.savBoq))}}</bdi> ${{escHtml(boqRateDisp)}} (<bdi dir="ltr">${{isSaving ? '-' : '+'}}${{fmtFlex(Math.abs(ec.savPct))}}%</bdi>)</span>
            </div>
          </div>
        </div>
      `;
    }}

    const baseOriginQty = Number(proj.analysis_quantity_exact != null ? proj.analysis_quantity_exact : (proj.analysis_quantity || 1));
    const liveBps = computeLiveBreakpoints(state, res, baseOriginQty);
    if (liveBps.length === 3) {{
      const bpLabels = [t.bpSmall, t.bpBase, t.bpLarge];
      const bpCards = liveBps.map((bp, idx) => {{
        const isCurrent = Math.abs(bp.qty - res.liveQty) < 0.01 || (idx === 1 && Math.abs(res.liveQty - baseOriginQty) < 0.01);
        const deltaTxt = idx === 1 ? '0.00%' : `${{bp.deltaPct > 0 ? '+' : ''}}${{fmtFlex(bp.deltaPct)}}%`;
        return `
          <button type="button" class="scale-card${{isCurrent ? ' active' : ''}}" data-apply-qty="${{bp.qty}}">
            <span class="scale-lbl">${{escHtml(bpLabels[idx])}}</span>
            <span class="scale-qty"><bdi dir="ltr" class="mono">${{fmtFlex(bp.qty)}}</bdi> ${{escHtml(unitDisp)}}</span>
            <span class="scale-rate mono" dir="ltr">${{fmt(bp.netBoq)}}</span>
            <span class="scale-delta mono" dir="ltr">${{deltaTxt}}</span>
          </button>
        `;
      }}).join('');
      rightHtml = `
        <div class="decision-col" id="qty-bp-card">
          <h2 class="section-h2-sm">${{escHtml(t.bpTitle)}}</h2>
          <div class="scale-grid">${{bpCards}}</div>
        </div>
      `;
    }}

    if (leftHtml || rightHtml) {{
      decEl.style.display = 'grid';
      decEl.style.gridTemplateColumns = (leftHtml && rightHtml) ? '' : '1fr';
      decEl.innerHTML = leftHtml + rightHtml;
      decEl.querySelectorAll('[data-apply-qty]').forEach((box) => {{
        box.addEventListener('click', () => {{
          const q = parseFloat(box.getAttribute('data-apply-qty'));
          if (Number.isFinite(q) && q > 0) {{
            state.project._live_qty = q;
            renderAll();
          }}
        }});
      }});
    }} else {{
      decEl.style.display = 'none';
      decEl.innerHTML = '';
    }}
  }}

  // Collapsible Editable Rate Build-Up Ledger
  const matRows = [];
  const crewRows = [];
  const burdenRows = [];
  const equipRows = [];
  const levyRows = [];

  res.computedStages.forEach((st, sIdx) => {{
    st.comps.forEach((c, cIdx) => {{
      const bu = c.buildup;
      const btype = bu && bu.type ? bu.type : null;
      const ps = c.price_survey || {{}};
      if (btype === 'worker_allowance' || btype === 'overtime_shift') {{
        burdenRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }} else if (btype === 'crew_productivity' || (!btype && c.category === 'labor')) {{
        crewRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }} else if (btype === 'equipment_productivity' || btype === 'reuses' || btype === 'freight_trip' || ['equipment', 'logistics', 'subcontract', 'other'].includes(c.category)) {{
        equipRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }} else {{
        matRows.push({{ st, sIdx, c, cIdx, bu, ps }});
      }}
    }});
    (st.adders || []).forEach((a, aIdx) => {{
      levyRows.push({{ kind: 'adder', st, sIdx, a, aIdx }});
    }});
    if (st.margin) {{
      levyRows.push({{ kind: 'margin', st, sIdx, m: st.margin }});
    }}
    (st.computedTaxes || []).forEach((tx, tIdx) => {{
      if (tx && tx.recoverable === false && Number(tx.pct || 0) > 0) {{
        levyRows.push({{ kind: 'non_rec_tax', st, sIdx, tx, tIdx }});
      }}
    }});
  }});

  let tablesHtml = '';

  if (matRows.length > 0) {{
    let matSub = 0;
    const rows = matRows.map(({{ sIdx, c, cIdx, ps }}) => {{
      const workQ = c.cost_basis === 'lump_sum_amortized'
        ? c.raw_quantity_input
        : (hasConv ? (c.eng_raw_quantity_input != null ? c.eng_raw_quantity_input : c.raw_quantity_input / engFactor) : c.raw_quantity_input);
      const dispCost = hasConv ? c.costWork : c.cost;
      matSub += dispCost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      const isForeignCur = String(c.currency || '').trim().toUpperCase() !== cur.toUpperCase();
      const lbParts = Array.isArray(c.loss_breakdown)
        ? c.loss_breakdown.filter((it) => Number(it && it.pct ? it.pct : 0) > 0).map((it) => {{
            const pTxt = fmtFlex(Number(it.pct) * 100);
            const rsn = String(it.reason || '').trim();
            return rsn ? `${{pTxt}}% ${{isAr ? sanitizeRtlText(rsn) : rsn}}` : `${{pTxt}}%`;
          }})
        : [];
      return `
        <tr>
          <td>
            <span style="font-weight:500;">${{escHtml(dispName)}}</span>
            ${{c.cost_basis === 'lump_sum_amortized' ? `<span class="sub-note">${{escHtml(t.lotLbl)}}</span>` : ''}}
            ${{lbParts.length > 0 ? `<span class="sub-note">${{escHtml(lbParts.join(' + '))}}</span>` : ''}}
          </td>
          <td>${{escHtml(fmtUnit(c.unit, uiLang))}}</td>
          <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
          <td class="num">
            <input class="num-in sm" type="number" step="any" min="0" data-edit="mat-qty" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(Number(workQ.toFixed(6))))}}"/>
          </td>
          <td class="num"><span class="ltr-num mono">${{fmtFlex(c.loss_multiplier)}}x</span></td>
          <td class="num">
            <div class="in-stack">
              <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
              ${{isForeignCur ? `<span class="sub-note">${{escHtml(fmtCurrency(c.currency, uiLang))}}</span>` : ''}}
            </div>
          </td>
          <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <details class="ca-accordion" ${{ledgerOpenState.mat ? 'open' : ''}} data-ledger-key="mat">
        <summary>
          <span class="acc-left"><span class="acc-code mono" dir="ltr">01</span><span class="acc-title">${{escHtml(t.tblMat)}}</span></span>
          <span class="acc-right"><strong class="mono"><bdi dir="ltr">${{fmt(matSub)}}</bdi> ${{escHtml(workRateDisp)}}</strong>${{CHEV_SVG}}</span>
        </summary>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th>${{escHtml(t.colUnit)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colQty)}}</th>
                <th class="num">${{escHtml(t.colWaste)}}</th>
                <th class="num">${{escHtml(t.colRate)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </details>
    `;
  }}

  if (crewRows.length > 0) {{
    let crewSub = 0;
    const rows = crewRows.map(({{ sIdx, c, cIdx, bu, ps }}) => {{
      const dispCost = hasConv ? c.costWork : c.cost;
      crewSub += dispCost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      const isForeignCur = String(c.currency || '').trim().toUpperCase() !== cur.toUpperCase();
      if (bu && bu.type === 'crew_productivity') {{
        const memberHtml = (bu.crew || []).map((m, mIdx) => `
          <tr>
            <td>${{escHtml(isAr ? sanitizeRtlText(m.role) : m.role)}}</td>
            <td class="num">${{formatRangeBadge(m.daily_wage_low, m.daily_wage_high, c.currency, t)}}</td>
            <td class="num">
              <input class="num-in xs" type="number" step="any" min="0.01" data-edit="crew-cnt" data-s="${{sIdx}}" data-c="${{cIdx}}" data-m="${{mIdx}}" value="${{escHtml(String(m.count))}}"/>
            </td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in" type="number" step="any" min="0" data-edit="crew-wage" data-s="${{sIdx}}" data-c="${{cIdx}}" data-m="${{mIdx}}" value="${{escHtml(fmtInputRate(m.daily_wage_mean))}}"/>
                ${{isForeignCur ? `<span class="sub-note">${{escHtml(fmtCurrency(c.currency, uiLang))}}</span>` : ''}}
              </div>
            </td>
            <td class="num"><span class="ltr-num mono">${{fmt(Number(m.count) * Number(m.daily_wage_mean))}}</span></td>
            <td class="num">-</td>
            <td class="num">-</td>
          </tr>
        `).join('');

        const outUnitNote = isAr
          ? `${{fmtUnit(bu.output_unit, 'ar')}} لكل يوم`
          : `${{fmtUnit(bu.output_unit, 'en')}}/day`;

        const shHtml = bu.site_hours ? `
          <div class="sub-note" style="margin-top:5px;display:flex;flex-wrap:wrap;align-items:center;gap:6px;">
            <span>${{escHtml(t.netHrsLbl)}} <bdi dir="ltr">${{fmtFlex(bu.site_hours.paid_shift_hours)}}</bdi>:</span>
            <input class="num-in xs" type="number" step="any" min="0.5" max="${{escHtml(String(bu.site_hours.paid_shift_hours || 24))}}" data-edit="crew-net-hrs" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.site_hours.net_productive_hours))}}"/>
            ${{bu.site_hours.loss_reason ? `<span>(${{escHtml(isAr ? sanitizeRtlText(bu.site_hours.loss_reason) : bu.site_hours.loss_reason)}})</span>` : ''}}
          </div>
        ` : '';

        return memberHtml + `
          <tr class="crew-subrow">
            <td colspan="4">
              <div>${{escHtml(dispName)}}</div>
              ${{shHtml}}
            </td>
            <td class="num mono"><bdi dir="ltr">${{fmt(c.unit_cost_native)}}</bdi> ${{escHtml(fmtCurrency(c.currency, uiLang))}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.01" data-edit="crew-out" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.daily_output))}}"/>
                <span class="sub-note">${{escHtml(outUnitNote)}}</span>
              </div>
            </td>
            <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}

      return `
        <tr>
          <td><span style="font-weight:500;">${{escHtml(dispName)}}</span></td>
          <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
          <td class="num"><bdi dir="ltr" class="mono">${{fmtFlex(hasConv ? (c.eng_raw_quantity_input || c.raw_quantity_input) : c.raw_quantity_input)}}</bdi> ${{escHtml(fmtUnit(c.unit, uiLang))}}</td>
          <td class="num">
            <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
          </td>
          <td class="num">-</td>
          <td class="num">-</td>
          <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <details class="ca-accordion" ${{ledgerOpenState.crew ? 'open' : ''}} data-ledger-key="crew">
        <summary>
          <span class="acc-left"><span class="acc-code mono" dir="ltr">02</span><span class="acc-title">${{escHtml(t.tblCrew)}}</span></span>
          <span class="acc-right"><strong class="mono"><bdi dir="ltr">${{fmt(crewSub)}}</bdi> ${{escHtml(workRateDisp)}}</strong>${{CHEV_SVG}}</span>
        </summary>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colRole)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colCount)}}</th>
                <th class="num">${{escHtml(t.colWage)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colDailyCost)}}</th>
                <th class="num">${{escHtml(t.colOutput)}}</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </details>
    `;
  }}

  if (burdenRows.length > 0) {{
    let burdenSub = 0;
    const rows = burdenRows.map(({{ sIdx, c, cIdx, bu }}) => {{
      const dispCost = hasConv ? c.costWork : c.cost;
      burdenSub += dispCost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      const isForeignCur = String(c.currency || '').trim().toUpperCase() !== cur.toUpperCase();
      const fxSub = isForeignCur ? `<span class="sub-note">${{escHtml(fmtCurrency(c.currency, uiLang))}}</span>` : '';
      if (bu && bu.type === 'worker_allowance') {{
        const pUnitLbl = fmtUnit(bu.period_unit || c.unit, uiLang);
        return `
          <tr>
            <td>
              <span style="font-weight:500;">${{escHtml(dispName)}}</span>
              <span class="sub-note"><bdi dir="ltr">${{fmtFlex(bu.paid_man_days)}}</bdi> ${{escHtml(fmtUnit('person-day', uiLang))}} (${{escHtml(pUnitLbl)}})</span>
            </td>
            <td class="num">${{formatRangeBadge(bu.period_cost_low, bu.period_cost_high, c.currency, t)}}</td>
            <td class="num">
              <div style="display:inline-flex;gap:6px;align-items:flex-start;">
                <div class="in-stack">
                  <input class="num-in xs" type="number" step="any" min="0.01" data-edit="allow-workers" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.workers_shared))}}"/>
                  <span class="sub-note">${{escHtml(t.workersLbl)}}</span>
                </div>
                <div class="in-stack">
                  <input class="num-in xs" type="number" step="any" min="0.01" data-edit="allow-days" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.days_per_period))}}"/>
                  <span class="sub-note">${{escHtml(t.daysLbl)}}</span>
                </div>
              </div>
            </td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0" data-edit="allow-extra" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.extra_period_cost || 0))}}"/>
                <span class="sub-note">${{escHtml(fmtCurrency(c.currency, uiLang))}}</span>
              </div>
            </td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in" type="number" step="any" min="0" data-edit="allow-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.period_cost_mean))}}"/>
                ${{fxSub}}
              </div>
            </td>
            <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}
      const outUnitNote = isAr
        ? `${{fmtUnit(bu.output_unit, 'ar')}} لكل يوم`
        : `${{fmtUnit(bu.output_unit, 'en')}}/day`;
      return `
        <tr>
          <td>
            <span style="font-weight:500;">${{escHtml(dispName)}}</span>
            <span class="sub-note"><bdi dir="ltr">${{fmtFlex(bu.daily_output)}}</bdi> ${{escHtml(outUnitNote)}} (<bdi dir="ltr">x${{fmtFlex(bu.overtime_multiplier)}}</bdi>)</span>
          </td>
          <td class="num">${{formatRangeBadge(bu.crew_daily_wage_low, bu.crew_daily_wage_high, c.currency, t)}}</td>
          <td class="num">
            <div style="display:inline-flex;gap:6px;align-items:flex-start;">
              <div class="in-stack">
                <input class="num-in xs" type="number" step="any" min="0" max="1" data-edit="ot-occ" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.occurrence_share != null ? bu.occurrence_share : 1))}}"/>
                <span class="sub-note">${{escHtml(t.occLbl)}}</span>
              </div>
              <div class="in-stack">
                <input class="num-in xs" type="number" step="any" min="0" data-edit="ot-hrs" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.overtime_hours))}}"/>
                <span class="sub-note">${{escHtml(t.otHrsLbl)}}</span>
              </div>
            </div>
          </td>
          <td class="num">
            <div class="in-stack">
              <input class="num-in sm" type="number" step="any" min="0" data-edit="ot-meal" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.evening_meal_per_worker || 0))}}"/>
              <span class="sub-note">${{escHtml(t.mealLbl)}} (<bdi dir="ltr">${{fmtFlex(bu.crew_headcount || 0)}}</bdi>)</span>
            </div>
          </td>
          <td class="num">
            <div class="in-stack">
              <input class="num-in" type="number" step="any" min="0" data-edit="ot-wage" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.crew_daily_wage_mean))}}"/>
              ${{fxSub}}
            </div>
          </td>
          <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <details class="ca-accordion" ${{ledgerOpenState.burden ? 'open' : ''}} data-ledger-key="burden">
        <summary>
          <span class="acc-left"><span class="acc-code mono" dir="ltr">03</span><span class="acc-title">${{escHtml(t.tblBurden)}}</span></span>
          <span class="acc-right"><strong class="mono"><bdi dir="ltr">${{fmt(burdenSub)}}</bdi> ${{escHtml(workRateDisp)}}</strong>${{CHEV_SVG}}</span>
        </summary>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colFactor)}}</th>
                <th class="num">${{escHtml(t.colExtras)}}</th>
                <th class="num">${{escHtml(t.colRate)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </details>
    `;
  }}

  if (equipRows.length > 0) {{
    let equipSub = 0;
    const rows = equipRows.map(({{ sIdx, c, cIdx, bu, ps }}) => {{
      const dispCost = hasConv ? c.costWork : c.cost;
      equipSub += dispCost;
      const dispName = isAr ? sanitizeRtlText(c.name) : c.name;
      const isForeignCur = String(c.currency || '').trim().toUpperCase() !== cur.toUpperCase();
      const fxSub = isForeignCur ? `<span class="sub-note">${{escHtml(fmtCurrency(c.currency, uiLang))}}</span>` : '';
      if (bu && bu.type === 'freight_trip') {{
        const pUnitLbl = fmtUnit(bu.payload_unit || c.unit, uiLang);
        return `
          <tr>
            <td>
              <span style="font-weight:500;">${{escHtml(dispName)}}</span>
              <span class="sub-note"><bdi dir="ltr">${{fmtFlex(bu.material_qty_per_output)}}</bdi> ${{escHtml(pUnitLbl)}}</span>
            </td>
            <td>
              <div class="in-stack" style="align-items:flex-start;">
                <input class="num-in sm" type="number" step="any" min="0" data-edit="freight-unload" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.unloading_cost_per_trip || 0))}}"/>
                <span class="sub-note">${{escHtml(t.unloadLbl)}} (${{escHtml(fmtCurrency(c.currency, uiLang))}})</span>
              </div>
            </td>
            <td class="num">${{formatRangeBadge(bu.trip_cost_low, bu.trip_cost_high, c.currency, t)}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.01" data-edit="freight-cap" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.payload_capacity))}}"/>
                <span class="sub-note">${{escHtml(t.payloadLbl)}} (${{escHtml(pUnitLbl)}})</span>
              </div>
            </td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in" type="number" step="any" min="0" data-edit="freight-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.trip_cost_mean))}}"/>
                ${{fxSub}}
              </div>
            </td>
            <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}
      if (bu && bu.type === 'reuses') {{
        return `
          <tr>
            <td><span style="font-weight:500;">${{escHtml(dispName)}}</span></td>
            <td><bdi dir="ltr" class="mono">${{fmtFlex(bu.material_qty_per_use)}}</bdi> ${{escHtml(fmtUnit(c.unit, uiLang))}}</td>
            <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.1" data-edit="reuses-cnt" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.reuses_count))}}"/>
                <span class="sub-note">${{escHtml(t.reusesLbl)}}</span>
              </div>
            </td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
                ${{fxSub}}
              </div>
            </td>
            <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}
      if (bu && bu.type === 'equipment_productivity') {{
        const outUnitNote = isAr
          ? `${{fmtUnit(bu.output_unit, 'ar')}} لكل يوم`
          : `${{fmtUnit(bu.output_unit, 'en')}}/day`;
        return `
          <tr>
            <td><span style="font-weight:500;">${{escHtml(dispName)}}</span></td>
            <td><span class="ltr-num mono">${{fmtFlex(bu.equipment_count)}}x</span></td>
            <td class="num">${{formatRangeBadge(bu.daily_rental_low, bu.daily_rental_high, c.currency, t)}}</td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in sm" type="number" step="any" min="0.01" data-edit="equip-out" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(String(bu.daily_output))}}"/>
                <span class="sub-note">${{escHtml(outUnitNote)}}</span>
              </div>
            </td>
            <td class="num">
              <div class="in-stack">
                <input class="num-in" type="number" step="any" min="0" data-edit="equip-rent" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(bu.daily_rental_mean))}}"/>
                ${{fxSub}}
              </div>
            </td>
            <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
          </tr>
        `;
      }}

      const basisQty = fmtFlex(hasConv ? (c.eng_raw_quantity_input || c.raw_quantity_input) : c.raw_quantity_input);
      const uDisp = fmtUnit(c.unit, uiLang);
      const basisHtml = c.cost_basis === 'lump_sum_amortized'
        ? `<bdi dir="ltr" class="mono">${{escHtml(String(fmtFlex(c.raw_quantity_input)))}}</bdi> ${{escHtml(uDisp)}} (${{escHtml(t.lotLbl)}})`
        : `<bdi dir="ltr" class="mono">${{escHtml(String(basisQty))}}</bdi> ${{escHtml(uDisp)}}`;
      return `
        <tr>
          <td><span style="font-weight:500;">${{escHtml(dispName)}}</span></td>
          <td>${{basisHtml}}</td>
          <td class="num">${{formatRangeBadge(ps.low_native_effective, ps.high_native_effective, c.currency, t)}}</td>
          <td class="num"><span class="ltr-num mono">${{fmtFlex(c.loss_multiplier)}}x</span></td>
          <td class="num">
            <div class="in-stack">
              <input class="num-in" type="number" step="any" min="0" data-edit="unit-cost" data-s="${{sIdx}}" data-c="${{cIdx}}" value="${{escHtml(fmtInputRate(c.unit_cost_native))}}"/>
              ${{fxSub}}
            </div>
          </td>
          <td class="num"><strong class="ltr-num mono">${{fmt(dispCost)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <details class="ca-accordion" ${{ledgerOpenState.equip ? 'open' : ''}} data-ledger-key="equip">
        <summary>
          <span class="acc-left"><span class="acc-code mono" dir="ltr">04</span><span class="acc-title">${{escHtml(t.tblEquip)}}</span></span>
          <span class="acc-right"><strong class="mono"><bdi dir="ltr">${{fmt(equipSub)}}</bdi> ${{escHtml(workRateDisp)}}</strong>${{CHEV_SVG}}</span>
        </summary>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th>${{escHtml(t.colBasis)}}</th>
                <th class="num">${{escHtml(t.colRange)}}</th>
                <th class="num">${{escHtml(t.colFactor)}}</th>
                <th class="num">${{escHtml(t.colRate)}} (${{escHtml(curDisp)}})</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </details>
    `;
  }}

  if (levyRows.length > 0) {{
    let levySub = 0;
    const rows = levyRows.map((item) => {{
      if (item.kind === 'adder') {{
        const a = item.a;
        const dispName = isAr ? sanitizeRtlText(a.name) : a.name;
        const dispAmt = hasConv ? a.amtWork : a.amt;
        levySub += dispAmt;
        const pctVal = Number((Number(a.pct || 0) * 100).toFixed(4));
        return `
          <tr>
            <td><span style="font-weight:500;">${{escHtml(dispName)}}</span></td>
            <td>${{escHtml(isAr ? sanitizeRtlText(item.st.name) : item.st.name)}}</td>
            <td class="num">
              <input class="num-in xs" type="number" step="any" min="0" max="100" data-edit="adder-pct" data-s="${{item.sIdx}}" data-a="${{item.aIdx}}" value="${{escHtml(String(pctVal))}}"/>
            </td>
            <td class="num"><strong class="ltr-num mono">${{fmt(dispAmt)}}</strong></td>
          </tr>
        `;
      }}
      if (item.kind === 'non_rec_tax') {{
        const tx = item.tx;
        const dispName = isAr ? sanitizeRtlText(tx.name) : tx.name;
        const dispAmt = hasConv ? tx.amtWork : tx.amt;
        levySub += dispAmt;
        const pctVal = Number((Number(tx.pct || 0) * 100).toFixed(4));
        return `
          <tr>
            <td><span style="font-weight:500;">${{escHtml(dispName)}}</span></td>
            <td>${{escHtml(isAr ? sanitizeRtlText(item.st.name) : item.st.name)}}</td>
            <td class="num"><span class="ltr-num mono">${{escHtml(String(pctVal))}}%</span></td>
            <td class="num"><strong class="ltr-num mono">${{fmt(dispAmt)}}</strong></td>
          </tr>
        `;
      }}
      const m = item.m;
      const mTitle = isAr
        ? `هامش مرحلة: ${{sanitizeRtlText(item.st.actor)}}`
        : (m.label || `Markup: ${{item.st.actor}}`);
      const dispAmt = hasConv ? item.st.marginAmtWork : item.st.marginAmt;
      levySub += dispAmt;
      const pctVal = Number((Number(m.pct || 0) * 100).toFixed(4));
      return `
        <tr>
          <td><span style="font-weight:500;">${{escHtml(mTitle)}}</span></td>
          <td>${{escHtml(isAr ? sanitizeRtlText(item.st.name) : item.st.name)}}</td>
          <td class="num">
            <input class="num-in xs" type="number" step="any" min="0" max="95" data-edit="margin-pct" data-s="${{item.sIdx}}" value="${{escHtml(String(pctVal))}}"/>
          </td>
          <td class="num"><strong class="ltr-num mono">${{fmt(dispAmt)}}</strong></td>
        </tr>
      `;
    }}).join('');

    tablesHtml += `
      <details class="ca-accordion" ${{ledgerOpenState.levies ? 'open' : ''}} data-ledger-key="levies">
        <summary>
          <span class="acc-left"><span class="acc-code mono" dir="ltr">05</span><span class="acc-title">${{escHtml(t.tblLevies)}}</span></span>
          <span class="acc-right"><strong class="mono"><bdi dir="ltr">${{fmt(levySub)}}</bdi> ${{escHtml(workRateDisp)}}</strong>${{CHEV_SVG}}</span>
        </summary>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${{escHtml(t.colItem)}}</th>
                <th>${{escHtml(t.colBasis)}}</th>
                <th class="num">${{escHtml(t.colPct)}}</th>
                <th class="num">${{escHtml(t.colCost)}} (${{escHtml(workRateDisp)}})</th>
              </tr>
            </thead>
            <tbody>${{rows}}</tbody>
          </table>
        </div>
      </details>
    `;
  }}

  const tblContainer = document.getElementById('tables-container');
  tblContainer.innerHTML = tablesHtml;
  tblContainer.querySelectorAll('details[data-ledger-key]').forEach((el) => {{
    el.addEventListener('toggle', () => {{
      ledgerOpenState[el.getAttribute('data-ledger-key')] = el.open;
    }});
  }});

  // Sequential Calculation Equations (Left Bottom Column)
  const stepsEl = document.getElementById('steps-container');
  const eqBtn = document.getElementById('eq-toggle-btn');
  const eqChev = document.getElementById('eq-chevron');
  if (stepsEl) {{
    stepsEl.hidden = !eqOpen;
    if (eqBtn) eqBtn.setAttribute('aria-expanded', eqOpen ? 'true' : 'false');
    if (eqChev) eqChev.style.transform = eqOpen ? 'rotate(180deg)' : 'rotate(0deg)';
    const usePillarHdrs = res.livePillars && res.livePillars.length > 0;
    let lastPillar = -1;
    let shownConvHdr = false;
    stepsEl.innerHTML = res.liveSteps.map((stp) => {{
      let hdrHtml = '';
      if (usePillarHdrs) {{
        if (stp.pillar > 0 && PILLAR_DEFS[stp.pillar] && stp.pillar !== lastPillar) {{
          lastPillar = stp.pillar;
          hdrHtml = `<div class="pillar-step-hdr">${{escHtml(isAr ? PILLAR_DEFS[stp.pillar].ar : PILLAR_DEFS[stp.pillar].en)}}</div>`;
        }} else if (stp.isFinalConv && !shownConvHdr) {{
          shownConvHdr = true;
          hdrHtml = `<div class="pillar-step-hdr">${{escHtml(t.convStepHdr)}}</div>`;
        }}
      }}
      return hdrHtml + `
        <div class="step-row${{stp.isTotal ? ' total-step' : ''}}${{stp.isSubtotal ? ' subtotal-step' : ''}}">
          <div class="step-top">
            <span class="step-name"><span class="mono" style="color:var(--accent);margin-inline-end:6px;">${{escHtml(String(stp.step))}}.</span>${{escHtml(isAr ? stp.titleAr : stp.titleEn)}}</span>
          </div>
          <div class="step-basis">${{escHtml(isAr ? stp.basisAr : stp.basisEn)}}</div>
          <div class="step-eq-line">
            <code class="step-formula" dir="${{isAr ? 'rtl' : 'ltr'}}">${{escHtml(isAr ? wrapRtlMath(stp.formula) : stp.formula)}}</code>
            <span class="step-unit">${{escHtml(isAr ? stp.unitAr : stp.unitEn)}}</span>
          </div>
        </div>
      `;
    }}).join('');
  }}

  // Right Bottom Column: Market Range & Audit Gate + Sensitivity Strip + Verified Price Sources
  const rightCol = document.getElementById('right-audit-col');
  if (rightCol) {{
    let rightBlocks = '';

    // 1. Market Range & Audit Gate
    const lowRef = mr ? Number(mr.market_low) : res.lowRate;
    const highRef = mr ? Number(mr.market_high) : res.highRate;
    const inEnv = displayNet >= lowRef && displayNet <= highRef;
    const pctPos = highRef > lowRef ? Math.min(96, Math.max(4, ((displayNet - lowRef) / (highRef - lowRef)) * 100)) : 50;
    const chkList = vg.checks || [];
    const passedCnt = chkList.filter((ch) => ch.passed).length;
    const chkRows = chkList.map((ch) => `
      <tr>
        <td>${{escHtml(isAr ? ch.label_ar : ch.label_en)}}</td>
        <td><span class="status-txt ${{ch.passed ? 'ok' : 'warn'}}">${{ch.passed ? escHtml(t.pass) : escHtml(t.review)}}</span></td>
        <td style="color:var(--fg-muted);">${{escHtml(isAr ? ch.detail_ar : ch.detail_en)}}</td>
      </tr>
    `).join('');

    rightBlocks += `
      <div class="audit-block">
        <div class="audit-head">
          <h2 class="section-h2-sm">${{escHtml(t.gaugeTitle)}}</h2>
          <span class="audit-pill mono ${{gateOk && inEnv ? 'ok' : 'warn'}}"><span class="audit-dot"></span>${{escHtml(gateOk && inEnv ? t.auditPassBadge : t.auditReviewBadge)}}</span>
        </div>
        <div class="gauge-wrap">
          <div class="gauge-track">
            <div class="gauge-band"></div>
            <div class="gauge-marker" style="left:${{pctPos.toFixed(1)}}%;"></div>
          </div>
          <div class="gauge-labels mono">
            <span>${{fmtFlex(lowRef)}} ${{escHtml(boqRateDisp)}}</span>
            <span style="color:var(--accent);font-weight:600;">${{fmt(displayNet)}}</span>
            <span>${{fmtFlex(highRef)}} ${{escHtml(boqRateDisp)}}</span>
          </div>
        </div>
        ${{chkList.length > 0 ? `
          <details class="sub-drawer" ${{drawerOpenState.auditChecks ? 'open' : ''}} data-drawer-key="auditChecks">
            <summary>${{escHtml(t.auditChecksToggle)}} (<bdi dir="ltr" class="mono">${{passedCnt}}/${{chkList.length}}</bdi>)${{CHEV_SVG}}</summary>
            <div class="table-wrap"><table><tbody>${{chkRows}}</tbody></table></div>
          </details>
        ` : ''}}
      </div>
    `;

    // 2. Material Price Sensitivity (-10% / +10% / +20%)
    const sensItems = computeMaterialSensitivity(state, peelMarginActive);
    const sensCells = sensItems.map(({{ sh, rate }}) => `
        <div class="sens-cell">
          <div class="sens-k mono"><bdi dir="ltr">${{sh > 0 ? '+' : ''}}${{Math.round(sh * 100)}}%</bdi> ${{escHtml(t.sensMatLbl)}}</div>
          <div class="sens-v mono" dir="ltr">${{fmt(rate)}}</div>
        </div>
      `).join('');
    const sensDrivers = state.sensitivity || [];
    const sensTableRows = sensDrivers.map((d) => `
      <tr>
        <td>${{escHtml(isAr ? sanitizeRtlText(d.driver) : d.driver)}}</td>
        <td class="num mono"><span class="ltr-num">${{d.delta_minus_10_pct >= 0 ? '+' : ''}}${{fmt(d.delta_minus_10_pct)}}</span></td>
        <td class="num mono"><span class="ltr-num">${{d.delta_plus_10_pct >= 0 ? '+' : ''}}${{fmt(d.delta_plus_10_pct)}}</span></td>
        <td class="num mono"><span class="ltr-num">${{d.delta_plus_20_pct >= 0 ? '+' : ''}}${{fmt(d.delta_plus_20_pct)}}</span></td>
      </tr>
    `).join('');

    rightBlocks += `
      <div class="audit-block">
        <h3 class="section-h2-sm" style="font-size:14px;">${{escHtml(t.sensTitle)}}</h3>
        <div class="sens-strip">${{sensCells}}</div>
        ${{sensDrivers.length > 0 ? `
          <details class="sub-drawer" ${{drawerOpenState.sensAll ? 'open' : ''}} data-drawer-key="sensAll">
            <summary>${{escHtml(t.sensAllToggle)}} (<bdi dir="ltr" class="mono">${{sensDrivers.length}}</bdi>)${{CHEV_SVG}}</summary>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>${{escHtml(t.driver)}}</th>
                    <th class="num mono"><bdi dir="ltr">-10%</bdi></th>
                    <th class="num mono"><bdi dir="ltr">+10%</bdi></th>
                    <th class="num mono"><bdi dir="ltr">+20%</bdi></th>
                  </tr>
                </thead>
                <tbody>${{sensTableRows}}</tbody>
              </table>
            </div>
          </details>
        ` : ''}}
      </div>
    `;

    // 3. Verified Price Sources Register
    const srcs = state.sources_ledger || [];
    if (srcs.length > 0) {{
      const previewItems = [];
      const seenSummary = new Set();
      for (const s of srcs) {{
        const lbl = isAr ? sanitizeRtlText(s.item) : String(s.item || '');
        const cleanLbl = lbl.split('(')[0].trim();
        if (cleanLbl && !seenSummary.has(cleanLbl)) {{
          seenSummary.add(cleanLbl);
          previewItems.push(`${{cleanLbl}}${{s.as_of ? ` (${{s.as_of}})` : ''}}`);
          if (previewItems.length >= 4) break;
        }}
      }}
      const srcRows = srcs.map((s) => {{
        const rawU = String(s.source_url || '');
        const cleanU = safeHttpUrl(rawU);
        const urlCell = cleanU
          ? `<a class="src-link" dir="ltr" href="${{escHtml(cleanU)}}" target="_blank" rel="noopener noreferrer">${{escHtml(cleanU)}}</a>`
          : escHtml(rawU || '-');
        return `
          <tr>
            <td>${{escHtml(isAr ? sanitizeRtlText(s.item) : s.item)}}</td>
            <td><span class="ltr-num mono">${{escHtml(s.confidence)}}</span></td>
            <td class="num"><span class="ltr-num mono">${{escHtml(s.as_of || '-')}}</span></td>
            <td>${{urlCell}}</td>
          </tr>
        `;
      }}).join('');
      rightBlocks += `
        <div class="audit-block">
          <h3 class="section-h2-sm" style="font-size:14px;">${{escHtml(t.srcTitle)}}</h3>
          <p class="src-summary">${{escHtml(previewItems.join(' · '))}}</p>
          <details class="sub-drawer" ${{drawerOpenState.srcAll ? 'open' : ''}} data-drawer-key="srcAll">
            <summary>${{escHtml(t.srcAllToggle)}} (<bdi dir="ltr" class="mono">${{srcs.length}}</bdi>)${{CHEV_SVG}}</summary>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>${{escHtml(t.srcItem)}}</th>
                    <th>${{escHtml(t.srcConf)}}</th>
                    <th class="num">${{escHtml(t.srcDate)}}</th>
                    <th>${{escHtml(t.srcUrl)}}</th>
                  </tr>
                </thead>
                <tbody>${{srcRows}}</tbody>
              </table>
            </div>
          </details>
        </div>
      `;
    }}

    rightCol.innerHTML = rightBlocks;
    rightCol.querySelectorAll('details[data-drawer-key]').forEach((el) => {{
      el.addEventListener('toggle', () => {{
        drawerOpenState[el.getAttribute('data-drawer-key')] = el.open;
      }});
    }});
  }}

  // Bind live editable input listeners
  const qtyEl = document.getElementById('inp-boq-qty');
  if (qtyEl) {{
    qtyEl.addEventListener('change', (e) => {{
      const v = parseFloat(e.target.value);
      if (Number.isFinite(v) && v > 0) {{
        state.project._live_qty = v;
      }}
      renderAll();
    }});
  }}

  document.querySelectorAll('input[data-edit]').forEach((inp) => {{
    inp.addEventListener('change', (e) => {{
      const kind = e.target.getAttribute('data-edit');
      const sIdx = Number(e.target.getAttribute('data-s'));
      const cIdx = Number(e.target.getAttribute('data-c'));
      const mIdx = Number(e.target.getAttribute('data-m'));
      const aIdx = Number(e.target.getAttribute('data-a'));
      const val = parseFloat(e.target.value);
      if (!Number.isFinite(val) || val < 0) {{
        renderAll();
        return;
      }}
      if (kind === 'inhouse-ins-pct') {{
        if (val <= 100 && state.project) {{
          state.project.direct_labor_social_insurance_pct = val / 100;
        }}
        renderAll();
        return;
      }}
      if (kind === 'adder-pct') {{
        if (val <= 100 && state.stages[sIdx] && state.stages[sIdx].percentage_adders[aIdx]) {{
          state.stages[sIdx].percentage_adders[aIdx].pct = val / 100;
        }}
        renderAll();
        return;
      }}
      if (kind === 'margin-pct') {{
        if (val < 100 && state.stages[sIdx] && state.stages[sIdx].margin) {{
          state.stages[sIdx].margin.pct = val / 100;
        }}
        renderAll();
        return;
      }}
      const comp = state.stages[sIdx].components[cIdx];
      if (kind === 'unit-cost') {{
        comp.unit_cost_native = val;
        comp.unit_cost_native_exact = null;
        comp.raw_unit_cost_exact = null;
        comp._edited = true;
      }} else if (kind === 'mat-qty') {{
        comp._qty_edited = true;
        comp._work_qty = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-cnt' && comp.buildup && val > 0) {{
        comp.buildup.crew[mIdx].count = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-wage' && comp.buildup) {{
        comp.buildup.crew[mIdx].daily_wage_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-out' && comp.buildup && val > 0) {{
        comp.buildup.daily_output = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'crew-net-hrs' && comp.buildup && comp.buildup.site_hours && val > 0) {{
        comp.buildup.site_hours.net_productive_hours = val;
        comp.buildup.site_factor_explicit = false;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-cost' && comp.buildup) {{
        comp.buildup.period_cost_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-extra' && comp.buildup) {{
        comp.buildup.extra_period_cost = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-workers' && comp.buildup && val > 0) {{
        comp.buildup.workers_shared = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'allow-days' && comp.buildup && val > 0) {{
        comp.buildup.days_per_period = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-occ' && comp.buildup && val <= 1) {{
        comp.buildup.occurrence_share = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-hrs' && comp.buildup) {{
        comp.buildup.overtime_hours = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-meal' && comp.buildup) {{
        comp.buildup.evening_meal_per_worker = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'ot-wage' && comp.buildup) {{
        comp.buildup.crew_daily_wage_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'freight-cap' && comp.buildup && val > 0) {{
        comp.buildup.payload_capacity = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'freight-unload' && comp.buildup) {{
        comp.buildup.unloading_cost_per_trip = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'freight-cost' && comp.buildup) {{
        comp.buildup.trip_cost_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'reuses-cnt' && comp.buildup && val > 0) {{
        comp.buildup.reuses_count = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'equip-out' && comp.buildup && val > 0) {{
        comp.buildup.daily_output = val;
        syncComponentFromBuildup(comp, state.project);
      }} else if (kind === 'equip-rent' && comp.buildup) {{
        comp.buildup.daily_rental_mean = val;
        syncComponentFromBuildup(comp, state.project);
      }}
      renderAll();
    }});
  }});

  if (typeof requestAnimationFrame !== 'undefined') {{
    requestAnimationFrame(() => requestAnimationFrame(updateIndicators));
  }}
}}

function setDarkMode(dark) {{
  isDarkTheme = Boolean(dark);
  if (typeof document === 'undefined') return;
  document.documentElement.classList.toggle('dark', isDarkTheme);
  const btn = document.getElementById('theme-toggle-btn');
  const icon = document.getElementById('theme-toggle-icon');
  if (btn) btn.setAttribute('aria-pressed', isDarkTheme ? 'true' : 'false');
  if (icon) icon.innerHTML = isDarkTheme ? SUN_SVG : MOON_SVG;
}}

if (typeof document !== 'undefined') {{
  const headerEl = document.getElementById('site-header');
  if (headerEl && typeof window !== 'undefined') {{
    const onScroll = () => {{ headerEl.dataset.scrolled = window.scrollY > 24 ? 'true' : 'false'; }};
    window.addEventListener('scroll', onScroll, {{ passive: true }});
    onScroll();
  }}

  const langBtn = document.getElementById('lang-toggle-btn');
  if (langBtn) {{
    langBtn.addEventListener('click', () => {{
      uiLang = uiLang === 'en' ? 'ar' : 'en';
      renderAll();
    }});
  }}

  const themeBtn = document.getElementById('theme-toggle-btn');
  if (themeBtn) {{
    themeBtn.addEventListener('click', () => setDarkMode(!isDarkTheme));
  }}

  document.querySelectorAll('[data-viz-mode]').forEach((btn) => {{
    btn.addEventListener('click', () => {{
      vizMode = btn.getAttribute('data-viz-mode');
      if (lastComputedRes) renderVisualStage(lastComputedRes);
    }});
  }});

  const peelBtn = document.getElementById('btn-peel-margin');
  if (peelBtn) {{
    peelBtn.addEventListener('click', () => {{
      peelMarginActive = !peelMarginActive;
      renderAll();
    }});
  }}

  document.querySelectorAll('[data-site-preset]').forEach((btn) => {{
    btn.addEventListener('click', () => {{
      applySitePreset(btn.getAttribute('data-site-preset'));
      renderAll();
    }});
  }});

  document.querySelectorAll('[data-range-btn]').forEach((btn) => {{
    btn.addEventListener('click', () => {{
      applyRangeScenario(btn.getAttribute('data-range-btn'));
      renderAll();
    }});
  }});

  const eqBtn = document.getElementById('eq-toggle-btn');
  if (eqBtn) {{
    eqBtn.addEventListener('click', () => {{
      eqOpen = !eqOpen;
      renderAll();
    }});
  }}

  const resetBtn = document.getElementById('btn-reset');
  if (resetBtn) {{
    resetBtn.addEventListener('click', () => {{
      state = JSON.parse(JSON.stringify(BASE_DATA));
      rangeMode = 'mean';
      sitePreset = 'remote';
      peelMarginActive = false;
      activeLayerIdx = 1;
      renderAll();
    }});
  }}

  const printBtn = document.getElementById('btn-print');
  if (printBtn) {{
    printBtn.addEventListener('click', () => window.print());
  }}

  if (typeof window !== 'undefined') {{
    window.addEventListener('resize', updateIndicators);
    let _printSavedOpen = null;
    let _printSavedEqOpen = null;
    window.addEventListener('beforeprint', () => {{
      _printSavedOpen = [];
      document.querySelectorAll('details.ca-accordion, details.sub-drawer').forEach((d) => {{
        _printSavedOpen.push([d, d.open]);
        d.open = true;
      }});
      const stEl = document.getElementById('steps-container');
      if (stEl) {{
        _printSavedEqOpen = stEl.hidden;
        stEl.hidden = false;
      }}
    }});
    window.addEventListener('afterprint', () => {{
      if (Array.isArray(_printSavedOpen)) {{
        _printSavedOpen.forEach(([d, wasOpen]) => {{ d.open = wasOpen; }});
        _printSavedOpen = null;
      }}
      const stEl = document.getElementById('steps-container');
      if (stEl && _printSavedEqOpen !== null) {{
        stEl.hidden = _printSavedEqOpen;
        _printSavedEqOpen = null;
      }}
    }});
  }}
  if (document.fonts && document.fonts.ready) {{
    document.fonts.ready.then(updateIndicators);
  }}

  setDarkMode(true);
  renderAll();
}}
</script>
</body>
</html>
"""

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".ca_html_", suffix=".tmp", dir=str(out.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(page)
        os.replace(tmp_name, out)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError as cleanup_err:
            _ = cleanup_err
        raise
    return out
