#!/usr/bin/env python3
"""Builds the self-contained, offline-ready CostAnatomy Agent Skill archive (dist/costanatomy-skill.zip).

Zero external dependencies (100% Python 3 Standard Library).
Compatible with:
- ChatGPT (Plugins -> Skills -> Upload from your computer, <= 25 MB)
- Claude (Customize -> Skills -> Upload a skill, <= 30 MB, description <= 200 chars)
- Gemini (Skills -> Upload skill, <= 100 files / 100 MB)

Archive structure:
  costanatomy/SKILL.md
  costanatomy/LICENSE
  costanatomy/COMMERCIAL-LICENSE.md
  costanatomy/NOTICE
  costanatomy/scripts/costanatomy_run.py
  costanatomy/scripts/costanatomy/__init__.py
  costanatomy/scripts/costanatomy/__main__.py
  costanatomy/scripts/costanatomy/_attribution.py
  costanatomy/scripts/costanatomy/_backend.py
  costanatomy/scripts/costanatomy/_buildup.py
  costanatomy/scripts/costanatomy/connectors.py
  costanatomy/scripts/costanatomy/engine.py
  costanatomy/scripts/costanatomy/export_chat.py
  costanatomy/scripts/costanatomy/export_html.py
  costanatomy/scripts/costanatomy/export_xlsx.py
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

RUNNER_SCRIPT = '''#!/usr/bin/env python3
"""Self-contained CostAnatomy runner for offline Agent Skills (ChatGPT, Claude, Gemini, and local terminals)."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from costanatomy.__main__ import main as cli_main

    return int(cli_main())


if __name__ == "__main__":
    raise SystemExit(main())
'''


def build_skill_zip(out_zip: Path) -> Path:
    root_skill = REPO_ROOT / "SKILL.md"
    nested_skill = REPO_ROOT / "skills" / "costanatomy" / "SKILL.md"
    if not root_skill.is_file() or not nested_skill.is_file():
        raise FileNotFoundError("Missing SKILL.md or skills/costanatomy/SKILL.md")

    root_bytes = root_skill.read_bytes()
    nested_bytes = nested_skill.read_bytes()
    if root_bytes != nested_bytes:
        raise ValueError("SKILL.md and skills/costanatomy/SKILL.md must be byte-identical.")

    skill_text = root_bytes.decode("utf-8")
    lines = skill_text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("SKILL.md must start with YAML frontmatter '---'.")
    fm_end = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            fm_end = idx
            break
    if fm_end < 0:
        raise ValueError("SKILL.md YAML frontmatter is missing closing '---'.")
    fm_lines = lines[1:fm_end]
    desc_found = False
    for line in fm_lines:
        if line.startswith("description:"):
            desc = line.split(":", 1)[1].strip().strip('"').strip("'")
            desc_found = True
            if not desc or len(desc) > 200:
                raise ValueError(
                    f"SKILL.md description is {len(desc)} chars (must be 1..200 chars for Claude/ChatGPT/Gemini compatibility)."
                )
            break
    if not desc_found:
        raise ValueError("SKILL.md frontmatter is missing 'description:'.")

    pkg_dir = REPO_ROOT / "costanatomy"
    py_files = sorted(
        p for p in pkg_dir.rglob("*.py")
        if p.is_file() and "__pycache__" not in p.parts
    )
    if not py_files:
        raise FileNotFoundError(f"No Python modules found under {pkg_dir}")

    entries: list[tuple[Path, str]] = [
        (nested_skill, "costanatomy/SKILL.md"),
        (REPO_ROOT / "LICENSE", "costanatomy/LICENSE"),
        (REPO_ROOT / "COMMERCIAL-LICENSE.md", "costanatomy/COMMERCIAL-LICENSE.md"),
        (REPO_ROOT / "NOTICE", "costanatomy/NOTICE"),
    ]
    for py_path in py_files:
        rel_py = py_path.relative_to(pkg_dir).as_posix()
        entries.append((py_path, f"costanatomy/scripts/costanatomy/{rel_py}"))

    # Validate all required source files exist before touching destination archive
    prepared: list[tuple[str, bytes]] = []
    for src_file, arcname in entries:
        if not src_file.is_file():
            raise FileNotFoundError(f"Missing required asset for skill archive: {src_file}")
        prepared.append((arcname, src_file.read_bytes().replace(b"\r\n", b"\n")))

    file_count = len(prepared) + 1
    if file_count > 100:
        raise RuntimeError(f"Skill ZIP has {file_count} files (exceeds 100-file Gemini limit).")

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    fixed_dt = (2026, 12, 26, 0, 0, 0)
    fd, tmp_name = tempfile.mkstemp(prefix=".skill_zip_", suffix=".tmp", dir=str(out_zip.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(str(tmp_path), "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for arcname, raw_bytes in prepared:
                zinfo = zipfile.ZipInfo(arcname, date_time=fixed_dt)
                zinfo.compress_type = zipfile.ZIP_DEFLATED
                zinfo.create_system = 3
                zinfo.external_attr = 0o644 << 16
                zf.writestr(zinfo, raw_bytes)

            runner_info = zipfile.ZipInfo("costanatomy/scripts/costanatomy_run.py", date_time=fixed_dt)
            runner_info.compress_type = zipfile.ZIP_DEFLATED
            runner_info.create_system = 3
            runner_info.external_attr = 0o755 << 16
            zf.writestr(runner_info, RUNNER_SCRIPT.encode("utf-8"))

        size_kb = tmp_path.stat().st_size / 1024.0
        size_mb = size_kb / 1024.0
        if size_mb > 25.0:
            raise RuntimeError(f"Skill ZIP is {size_mb:.2f} MB (exceeds 25 MB ChatGPT limit).")
        os.replace(str(tmp_path), str(out_zip))
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError as cleanup_err:
            _ = cleanup_err
        raise

    print(f"Built {out_zip} ({size_kb:.1f} KB, {file_count} files)")
    return out_zip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Build self-contained costanatomy-skill.zip for ChatGPT, Claude, and Gemini"
    )
    ap.add_argument(
        "-o",
        "--out",
        default=str(REPO_ROOT / "dist" / "costanatomy-skill.zip"),
        help="Output path for costanatomy-skill.zip (default: dist/costanatomy-skill.zip)",
    )
    args = ap.parse_args(argv)
    build_skill_zip(Path(args.out).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
