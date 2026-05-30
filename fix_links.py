#!/usr/bin/env python3
"""
Fix mirror: rename URL-encoded filenames to MD5 hashes,
then rewrite all href references in every HTML file and index.html.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.parse
from pathlib import Path

MIRROR = Path("/Users/aslan/Proj/mirror")
PAGES = MIRROR / "pages"


def title_from_encoded(filename: str) -> str:
    """'%E9%A6%96%E9%A1%B5.html' -> '首页'"""
    stem = filename[: -len(".html")]
    return urllib.parse.unquote(stem)


def hash_filename(title: str) -> str:
    return hashlib.md5(title.encode()).hexdigest() + ".html"


def build_rename_map() -> dict[str, str]:
    """old filename -> new filename (only for encoded names)"""
    mapping = {}
    for f in PAGES.glob("*.html"):
        if "%" in f.name:
            title = title_from_encoded(f.name)
            new_name = hash_filename(title)
            mapping[f.name] = new_name
    return mapping


def rewrite_hrefs(html: str, rename_map: dict[str, str]) -> str:
    """Replace all href="OLD" with href="NEW" for renamed files."""
    def replacer(m: re.Match) -> str:
        old = m.group(1)
        # old may be bare filename or have ../ prefix stripped already
        basename = old.split("/")[-1]
        new_basename = rename_map.get(basename, basename)
        return f'href="{new_basename}"'

    # Match href="something.html" (with or without path prefix)
    return re.sub(r'href="([^"]*\.html)"', replacer, html)


def main():
    rename_map = build_rename_map()
    print(f"Files to rename: {len(rename_map)}")

    # Step 1: rename files
    for old_name, new_name in rename_map.items():
        old_path = PAGES / old_name
        new_path = PAGES / new_name
        if old_path.exists() and not new_path.exists():
            old_path.rename(new_path)
    print("Renamed files.")

    # Step 2: rewrite hrefs inside every page
    pages = list(PAGES.glob("*.html"))
    for i, page in enumerate(pages, 1):
        html = page.read_text(encoding="utf-8")
        new_html = rewrite_hrefs(html, rename_map)
        if new_html != html:
            page.write_text(new_html, encoding="utf-8")
        if i % 50 == 0:
            print(f"  rewritten {i}/{len(pages)} pages")
    print(f"Rewrote links in {len(pages)} pages.")

    # Step 3: rewrite index.html
    index = MIRROR / "index.html"
    html = index.read_text(encoding="utf-8")
    # index links are like href="pages/OLD"
    def index_replacer(m: re.Match) -> str:
        old = m.group(1)
        basename = old.split("/")[-1]
        new_basename = rename_map.get(basename, basename)
        return f'href="pages/{new_basename}"'

    new_html = re.sub(r'href="pages/([^"]*\.html)"', index_replacer, html)
    index.write_text(new_html, encoding="utf-8")
    print("Rewrote index.html.")

    print("Done.")


if __name__ == "__main__":
    main()
