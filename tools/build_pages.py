#!/usr/bin/env python3
"""Assemble the independent static sites for the ubuncast.org Pages deployment."""
import argparse
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
RULES = (
    (re.compile(r"https?://(?:www\.)?(?:tyclifford\.com|snick512\.github\.io)/UbunCastWiki(?=/|[#?\s\"'<>)]|$)/?", re.I), "https://ubuncast.org/wiki/"),
    (re.compile(r"https?://(?:www\.)?(?:tyclifford\.com|snick512\.github\.io)/UbunTunes(?=/|[#?\s\"'<>)]|$)/?", re.I), "https://ubuncast.org/Tunes/"),
    (re.compile(r"https?://(?:www\.)?(?:tyclifford\.com|snick512\.github\.io)/UbunCast(?=/|[#?\s\"'<>)]|$)/?", re.I), "https://ubuncast.org/"),
)

def copy_directory(source, target, *, ignore_names=()):
    if not source.is_dir():
        raise SystemExit(f"Missing site directory: {source}")
    # Do not follow symlinks outside the public site.
    for item in source.rglob("*"):
        if item.is_symlink():
            raise SystemExit(f"Unexpected symlink in site: {item}")
    shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", ".github", "__pycache__", "CNAME", *ignore_names))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wiki", type=Path, required=True)
    parser.add_argument("--tunes", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "_site")
    args = parser.parse_args()
    out = args.output.resolve()
    # Refuse to overwrite any existing content. Use a fresh build directory.
    if out.exists():
        raise SystemExit(f"Output already exists: {out}; choose a new, empty destination.")
    copy_directory(ROOT / "docs", out, ignore_names=("wiki", "Tunes"))
    wiki = out / "wiki"
    wiki.mkdir()
    for filename in ("index.html", "wiki.css", "wiki.js", "ubuncast.svg", "LICENSE.txt"):
        shutil.copyfile(args.wiki / filename, wiki / filename)
    for folder in ("topics", "screenshots"):
        copy_directory(args.wiki / folder, wiki / folder)
    copy_directory(args.tunes / "docs", out / "Tunes")
    # Legacy-link normalization is defensive: each source repo is also updated.
    for file in out.rglob("*"):
        if file.is_file() and file.suffix.lower() in {".html", ".md", ".css", ".js", ".json"}:
            source = file.read_text(encoding="utf-8")
            updated = source
            for pattern, replacement in RULES:
                updated = pattern.sub(replacement, updated)
            if updated != source:
                file.write_text(updated, encoding="utf-8")
    for path in ("index.html", "performance/index.html", "wiki/index.html", "wiki/screenshots/studio.png", "Tunes/index.html", "Tunes/app-icon.png"):
        if not (out / path).is_file():
            raise SystemExit(f"Missing required output: {path}")
    (out / ".nojekyll").touch()
    print(f"Assembled {out}: product, performance, wiki and Tunes")

if __name__ == "__main__":
    main()
