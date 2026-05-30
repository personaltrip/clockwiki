#!/usr/bin/env python3
"""
Full wiki mirror scraper.
Usage: python3 wiki_mirror.py
Re-run safely: already-downloaded pages are skipped automatically.
"""
from __future__ import annotations

import json
import time
import urllib.parse
from pathlib import Path

import requests
from bs4 import BeautifulSoup

import mirror_lib as lib

PAGES_FILE = lib.MIRROR / "pages.json"


def discover_pages() -> list[str]:
    visited: set[str] = set()
    queue = ["首页"]
    visited.add("首页")

    while queue:
        title = queue.pop(0)
        url = f"{lib.BASE_URL}/index.php?title={urllib.parse.quote(title)}"
        try:
            resp = lib.session.get(url, timeout=30)
        except Exception as e:
            print(f"  [discover err] {title}: {e}")
            continue
        if resp.status_code != 200:
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        content = soup.select_one("#mw-content-text, #content, .mw-body-content") or soup
        for a in content.find_all("a", href=True):
            t = lib.extract_title(a["href"])
            if t and not lib.should_skip_title(t) and t not in visited:
                visited.add(t)
                queue.append(t)

        print(f"  discovered {len(visited)} titles (queue: {len(queue)})  \r", end="", flush=True)
        time.sleep(0.3)

    print()
    return sorted(visited)


def scrape_page(title: str, idx: int, total: int) -> bool:
    out = lib.PAGES_DIR / lib.title_to_filename(title)
    if out.exists():
        print(f"[{idx}/{total}] skip: {title}")
        return True

    url = f"{lib.BASE_URL}/index.php?title={urllib.parse.quote(title)}"
    try:
        resp = lib.session.get(url, timeout=30)
        if resp.status_code != 200:
            print(f"[{idx}/{total}] HTTP {resp.status_code}: {title}")
            return False
        out.write_text(lib.process_page_html(resp.text), encoding="utf-8")
        print(f"[{idx}/{total}] ok: {title}")
        return True
    except Exception as e:
        print(f"[{idx}/{total}] error: {title} — {e}")
        return False


def main():
    lib.MIRROR.mkdir(exist_ok=True)
    lib.ASSETS_DIR.mkdir(exist_ok=True)
    lib.PAGES_DIR.mkdir(exist_ok=True)
    lib.load_asset_cache()

    if PAGES_FILE.exists():
        pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
        print(f"Loaded {len(pages)} pages from {PAGES_FILE}")
    else:
        print("Discovering pages via BFS link crawl...")
        pages = discover_pages()
        if not pages:
            print("No pages found — check connectivity.")
            return
        PAGES_FILE.write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved {len(pages)} page titles")

    total = len(pages)
    success = 0
    for i, title in enumerate(pages, 1):
        if scrape_page(title, i, total):
            success += 1
        time.sleep(0.4)
        if i % 30 == 0:
            lib.save_asset_cache()

    lib.save_asset_cache()
    lib.make_redirect_index()
    lib.build_search_index()

    print(f"\nDone: {success}/{total} pages")
    print(f"Open: {(lib.MIRROR / 'index.html').resolve()}")


if __name__ == "__main__":
    main()
