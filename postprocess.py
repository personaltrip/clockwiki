#!/usr/bin/env python3
"""
Post-process an existing mirror (run after wiki_mirror.py).
Applies all static-compatibility patches and rebuilds search index.
Usage: python3 postprocess.py
"""
from __future__ import annotations

import re
from pathlib import Path
from bs4 import BeautifulSoup

import mirror_lib as lib


def patch_existing_pages():
    """Re-apply the full processing pipeline to already-downloaded pages.
    Used when postprocess logic changes and needs to be re-applied."""
    pages = list(lib.PAGES_DIR.glob("*.html"))
    lib.load_asset_cache()

    for i, path in enumerate(pages, 1):
        html = path.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "html.parser")

        changed = False

        # Remove login elements
        for sel in [
            "#pt-login", "#pt-createaccount", "#pt-logout",
            ".mw-portlet-personal", "#p-personal",
            "li[id^='pt-']", ".right-off-canvas-menu",
        ]:
            for el in soup.select(sel):
                el.decompose()
                changed = True

        # Remove dead tool links
        for a in soup.find_all("a", href="#"):
            text = a.get_text(strip=True)
            if text in ("链入页面", "相关更改", "特殊页面", "登录", ""):
                parent = a.parent
                (parent if parent and parent.name in ("li", "span") else a).decompose()
                changed = True

        # Fix skins/resources paths
        html_str = str(soup)
        new_str = re.sub(r'src="(skins/)', r'src="../\1', html_str)
        new_str = re.sub(r'src="(resources/)', r'src="../\1', new_str)
        if new_str != html_str:
            soup = BeautifulSoup(new_str, "html.parser")
            changed = True

        # Fix 剧本 nav fragment
        for a in soup.find_all("a", href=lib.HOME_HASH):
            if a.get_text(strip=True) == "剧本":
                a["href"] = lib.HOME_HASH + "#官方剧本"
                changed = True

        # Inject search script (only if not already present)
        page_html = str(soup)
        if "search.html" not in page_html:
            body = soup.find("body")
            if body:
                from bs4 import BeautifulSoup as BS
                body.append(BS(lib.SEARCH_SCRIPT, "html.parser"))
                changed = True

        if changed:
            path.write_text(str(soup), encoding="utf-8")

        if i % 50 == 0:
            print(f"  {i}/{len(pages)}")

    print(f"Patched {len(pages)} pages")


if __name__ == "__main__":
    print("Rebuilding index and search...")
    lib.make_redirect_index()
    lib.build_search_index()
    print("Patching pages...")
    patch_existing_pages()
    print("Done.")
