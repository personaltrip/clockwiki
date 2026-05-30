#!/usr/bin/env python3
"""
Incremental mirror updater — run manually to sync with the source wiki.

Usage:
    python3 update_mirror.py          # check all pages, re-download changed ones
    python3 update_mirror.py --force  # re-download all pages regardless

How it works:
    1. For each known page, fetch the live wgCurRevisionId and compare with
       the stored value in revision_cache.json. Only changed pages are re-downloaded.
    2. BFS-discover any new pages not yet in pages.json.
    3. Re-download changed + new pages through the same pipeline as the initial scrape.
    4. Rebuild search_index.json.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

from bs4 import BeautifulSoup

import mirror_lib as lib

PAGES_FILE = lib.MIRROR / "pages.json"
REV_CACHE_FILE = lib.MIRROR / "revision_cache.json"


# ---------------------------------------------------------------------------
# Revision detection
# ---------------------------------------------------------------------------

def get_live_revision(title: str) -> int | None:
    url = f"{lib.BASE_URL}/index.php?title={urllib.parse.quote(title)}"
    try:
        resp = lib.session.get(url, timeout=20)
        if resp.status_code != 200:
            return None
        m = re.search(r'"wgCurRevisionId"\s*:\s*(\d+)', resp.text)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def get_live_html(title: str) -> str | None:
    url = f"{lib.BASE_URL}/index.php?title={urllib.parse.quote(title)}"
    try:
        resp = lib.session.get(url, timeout=30)
        return resp.text if resp.status_code == 200 else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# New page discovery
# ---------------------------------------------------------------------------

def discover_new_pages(known: set[str]) -> list[str]:
    new: list[str] = []
    visited = set(known)
    queue = ["首页"]

    while queue:
        title = queue.pop(0)
        url = f"{lib.BASE_URL}/index.php?title={urllib.parse.quote(title)}"
        try:
            resp = lib.session.get(url, timeout=20)
        except Exception:
            continue
        if resp.status_code != 200:
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        content = soup.select_one("#mw-content-text, .mw-body-content") or soup
        for a in content.find_all("a", href=True):
            t = lib.extract_title(a["href"])
            if t and not lib.should_skip_title(t) and t not in visited:
                visited.add(t)
                queue.append(t)
                new.append(t)

        print(f"  BFS: {len(visited)} known, {len(queue)} queued  \r", end="", flush=True)
        time.sleep(0.3)

    print()
    return new


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    force = "--force" in sys.argv

    if not PAGES_FILE.exists():
        print("pages.json not found — run wiki_mirror.py first.")
        sys.exit(1)

    pages: list[str] = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    rev_cache: dict[str, int] = {}
    if REV_CACHE_FILE.exists() and not force:
        rev_cache = json.loads(REV_CACHE_FILE.read_text())

    lib.load_asset_cache()

    # --- Phase 1: detect changed pages ---
    print(f"Checking {len(pages)} pages for changes...")
    changed: list[str] = []
    for i, title in enumerate(pages, 1):
        live_rev = get_live_revision(title)
        cached_rev = rev_cache.get(title)

        if live_rev is None:
            print(f"  [{i}/{len(pages)}] error fetching: {title}")
        elif force or cached_rev is None or live_rev != cached_rev:
            changed.append(title)
            tag = "new" if cached_rev is None else f"rev {cached_rev}->{live_rev}"
            print(f"  [{i}/{len(pages)}] changed ({tag}): {title}")
            rev_cache[title] = live_rev
        else:
            print(f"  [{i}/{len(pages)}] ok: {title}")
            rev_cache[title] = live_rev

        time.sleep(0.2)

    print(f"\n{len(changed)} pages need updating.")

    # --- Phase 2: discover new pages ---
    print("Checking for new pages via BFS...")
    new_pages = discover_new_pages(set(pages))
    if new_pages:
        print(f"Found {len(new_pages)} new pages.")
        pages.extend(new_pages)
        changed.extend(new_pages)
        PAGES_FILE.write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        print("No new pages.")

    # --- Phase 3: re-download changed pages ---
    if changed:
        print(f"\nRe-downloading {len(changed)} pages...")
        success = 0
        for i, title in enumerate(changed, 1):
            html = get_live_html(title)
            if html is None:
                print(f"  [{i}/{len(changed)}] FAIL: {title}")
                continue
            out = lib.PAGES_DIR / lib.title_to_filename(title)
            out.write_text(lib.process_page_html(html), encoding="utf-8")
            print(f"  [{i}/{len(changed)}] ok: {title}")
            success += 1
            time.sleep(0.4)
            if i % 30 == 0:
                lib.save_asset_cache()
        print(f"Updated {success}/{len(changed)} pages.")
    else:
        print("Nothing to update.")

    # --- Phase 4: save state and rebuild search index ---
    REV_CACHE_FILE.write_text(json.dumps(rev_cache, ensure_ascii=False, indent=2), encoding="utf-8")
    lib.save_asset_cache()

    if changed:
        print("Rebuilding search index...")
        lib.build_search_index()

    print(f"\nDone. {len(changed)} updated, {len(new_pages)} new.")


if __name__ == "__main__":
    main()
