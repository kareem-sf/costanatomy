#!/usr/bin/env python3
"""Builds the static GitHub Pages site for https://costanatomy.kareemsafwat.com into _site/.

Zero external dependencies (100% Python 3.10+ Standard Library).
Generates:
  - _site/index.html (with exact v0.0.1 skill ZIP SHA256 and size injected)
  - _site/costanatomy-skill.zip + _site/costanatomy-skill.zip.sha256 (100% isolated from demos)
  - _site/demos/curtain-wall.html (New Cairo curtain wall live interactive report)
  - _site/demos/plain-concrete.html (New Administrative Capital plain concrete live interactive report)
  - _site/og-preview.png + favicons + .nojekyll
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from costanatomy import __version__
from costanatomy.engine import load_and_analyze
from costanatomy.export_html import export_to_html
from scripts.build_skill_zip import build_skill_zip


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fp:
        while True:
            chunk = fp.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def build_pages_site(out_dir: Path) -> Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build deterministic offline skill ZIP (strictly isolated from site/ and demos/)
    zip_path = out_dir / "costanatomy-skill.zip"
    build_skill_zip(zip_path)
    with zipfile.ZipFile(str(zip_path), "r") as zf:
        for member in zf.namelist():
            if "demo" in member.lower() or "site/" in member.lower() or member.endswith(".html"):
                raise RuntimeError(f"Skill ZIP isolation breach: unexpected member '{member}'")

    zip_sha256 = _sha256_file(zip_path)
    zip_size_kb = max(1, round(zip_path.stat().st_size / 1024.0))
    (out_dir / "costanatomy-skill.zip.sha256").write_text(
        f"{zip_sha256}  costanatomy-skill.zip\n",
        encoding="utf-8",
    )

    # 2. Generate the two live interactive demos at build time (never committed to main)
    demos_dir = out_dir / "demos"
    demos_dir.mkdir(parents=True, exist_ok=True)
    demo_specs = [
        (REPO_ROOT / "examples" / "curtain_wall_egypt.json", demos_dir / "curtain-wall.html"),
        (REPO_ROOT / "examples" / "plain_concrete_nac_egypt.json", demos_dir / "plain-concrete.html"),
    ]
    for src_json, dst_html in demo_specs:
        res = load_and_analyze(src_json, include_sensitivity=True)
        if res["diagnostics"]:
            raise RuntimeError(f"Unexpected diagnostics in {src_json.name}: {res['diagnostics']}")
        if not res["verification_gate"]["strict_all_passed"]:
            raise RuntimeError(f"Verification gate failed for {src_json.name}")
        export_to_html(res, dst_html)
        html_txt = dst_html.read_text(encoding="utf-8")
        if "\u2014" in html_txt:
            raise RuntimeError(f"Em-dash found in generated demo {dst_html.name}")

    # 3. Copy OG preview image and favicons
    og_src = REPO_ROOT / "site" / "og-preview.png"
    if not og_src.is_file():
        raise FileNotFoundError(f"Missing required OG preview image: {og_src}")
    shutil.copy2(og_src, out_dir / "og-preview.png")

    fav_dir = REPO_ROOT / "assets" / "brand" / "favicon"
    for fav_name in (
        "favicon.svg",
        "favicon.ico",
        "favicon-16.png",
        "favicon-32.png",
        "favicon-48.png",
        "apple-touch-icon.png",
    ):
        fav_src = fav_dir / fav_name
        if not fav_src.is_file():
            raise FileNotFoundError(f"Missing required favicon asset: {fav_src}")
        shutil.copy2(fav_src, out_dir / fav_name)

    # 4. Render landing page with exact version, SHA256, and ZIP size
    tpl_path = REPO_ROOT / "site" / "index.html"
    index_html = tpl_path.read_text(encoding="utf-8")
    index_html = (
        index_html.replace("{{VERSION}}", __version__)
        .replace("{{SKILL_ZIP_SHA256}}", zip_sha256)
        .replace("{{SKILL_ZIP_SIZE_KB}}", str(zip_size_kb))
    )

    if "\u2014" in index_html:
        raise RuntimeError("Em-dash (U+2014) found in rendered index.html")
    low_html = index_html.lower()
    if "qsmind" in low_html or "qs mind" in low_html:
        raise RuntimeError("Forbidden QS Mind string found in rendered index.html")
    if "{{" in index_html or "}}" in index_html:
        raise RuntimeError("Unresolved template placeholder found in rendered index.html")

    (out_dir / "index.html").write_text(index_html, encoding="utf-8", newline="\n")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    print(
        f"Built GitHub Pages site at {out_dir} "
        f"(v{__version__}, costanatomy-skill.zip {zip_size_kb} KB, SHA256={zip_sha256})"
    )
    return out_dir


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build static GitHub Pages bundle for costanatomy.kareemsafwat.com")
    ap.add_argument(
        "-o",
        "--out",
        default=str(REPO_ROOT / "_site"),
        help="Output directory for generated Pages bundle (default: _site).",
    )
    args = ap.parse_args(argv)
    build_pages_site(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
