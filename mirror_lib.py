#!/usr/bin/env python3
"""
Shared processing logic for the wiki mirror.
Imported by wiki_mirror.py, postprocess.py, and update_mirror.py.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.parse
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://clocktower-wiki.gstonegames.com"
MIRROR = Path(__file__).parent / "mirror"
ASSETS_DIR = MIRROR / "assets"
PAGES_DIR = MIRROR / "pages"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": BASE_URL,
}

SKIP_PREFIXES = (
    "Special:", "特殊:", "Help:", "MediaWiki:", "Template:", "模板:",
    "Category:", "分类:", "File:", "文件:", "Image:", "图像:",
)

HOME_HASH = hashlib.md5("首页".encode()).hexdigest() + ".html"

session = requests.Session()
session.headers.update(HEADERS)

# url -> local relative path (from pages/ dir)
asset_cache: dict[str, str] = {}


# ---------------------------------------------------------------------------
# Filename helpers
# ---------------------------------------------------------------------------

def title_to_filename(title: str) -> str:
    encoded = urllib.parse.quote(title, safe="")
    if len(encoded) > 180:
        encoded = hashlib.md5(title.encode()).hexdigest()
    return encoded + ".html"


def asset_url_to_filename(url: str) -> str:
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1][:10]
    return hashlib.md5(url.encode()).hexdigest() + ext


def normalize_url(url: str) -> str:
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return BASE_URL + url
    return url


def extract_title(href: str) -> str | None:
    if "index.php" not in href or "title=" not in href:
        return None
    parsed = urllib.parse.urlparse(href)
    qs = urllib.parse.parse_qs(parsed.query)
    titles = qs.get("title", [])
    return titles[0] if titles else None


def should_skip_title(title: str) -> bool:
    return any(title.startswith(p) for p in SKIP_PREFIXES)


# ---------------------------------------------------------------------------
# Asset downloading
# ---------------------------------------------------------------------------

def load_asset_cache():
    global asset_cache
    cache_file = MIRROR / "asset_cache.json"
    if cache_file.exists():
        asset_cache = json.loads(cache_file.read_text())


def save_asset_cache():
    (MIRROR / "asset_cache.json").write_text(
        json.dumps(asset_cache, ensure_ascii=False), encoding="utf-8"
    )


def download_asset(url: str) -> str:
    """Download asset, cache it, return relative path from pages/ dir."""
    url = normalize_url(url)
    if not (url.startswith(BASE_URL) or url.startswith("/")):
        return url
    if url.startswith("data:"):
        return url

    if url in asset_cache:
        return asset_cache[url]

    filename = asset_url_to_filename(url)
    local_path = ASSETS_DIR / filename
    rel = f"../assets/{filename}"

    if not local_path.exists():
        try:
            resp = session.get(url, timeout=30)
            if resp.status_code == 200:
                local_path.write_bytes(resp.content)
            else:
                asset_cache[url] = url
                return url
        except Exception as e:
            print(f"  [asset err] {url}: {e}")
            asset_cache[url] = url
            return url

    asset_cache[url] = rel
    return rel


# ---------------------------------------------------------------------------
# HTML processing — single pipeline used by both initial scrape and updates
# ---------------------------------------------------------------------------

SEARCH_SCRIPT = """\
<script>
(function(){
  var forms=document.querySelectorAll('form[action*="index.php"],#searchform,#searchform-sidebar');
  forms.forEach(function(f){
    f.addEventListener('submit',function(e){
      e.preventDefault();
      var q=f.querySelector('input[name="search"]');
      if(q&&q.value.trim()) window.location.href='../search.html?q='+encodeURIComponent(q.value.trim());
    });
  });
  var inputs=document.querySelectorAll('input[name="search"],.mw-searchInput,#searchInput');
  inputs.forEach(function(inp){
    inp.addEventListener('keydown',function(e){
      if(e.key==='Enter'){e.preventDefault();if(inp.value.trim()) window.location.href='../search.html?q='+encodeURIComponent(inp.value.trim());}
    });
  });
})();
</script>"""


def process_page_html(html: str) -> str:
    """
    Full pipeline: rewrite links, download assets, remove login,
    fix skins/resources paths, wire search, fix nav fragment links.
    This is the single source of truth used by both wiki_mirror.py and update_mirror.py.
    """
    soup = BeautifulSoup(html, "html.parser")

    # 1. Rewrite internal wiki links (preserve fragments)
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue
        t = extract_title(href)
        if t:
            if should_skip_title(t):
                a["href"] = "#"
            else:
                fragment = urllib.parse.urlparse(href).fragment
                a["href"] = title_to_filename(t) + ("#" + fragment if fragment else "")
        elif href.startswith("/") and "index.php" not in href:
            a["href"] = BASE_URL + href

    # 2. Download CSS
    for tag in soup.find_all("link", rel=lambda r: r and "stylesheet" in r):
        if tag.get("href"):
            tag["href"] = download_asset(tag["href"])

    # 3. Download images + srcset
    for img in soup.find_all("img"):
        if img.get("src"):
            img["src"] = download_asset(img["src"])
        if img.get("srcset"):
            parts = []
            for part in img["srcset"].split(","):
                tokens = part.strip().split()
                if tokens:
                    tokens[0] = download_asset(tokens[0])
                    parts.append(" ".join(tokens))
            img["srcset"] = ", ".join(parts)

    # 4. Download JS
    for script in soup.find_all("script", src=True):
        script["src"] = download_asset(script["src"])

    # 5. Remove elements that don't work statically
    for sel in [
        "#p-search", ".mw-editsection", "#ca-edit", "#ca-ve-edit",
        "#ca-history", "#ca-talk", ".mw-indicators", "#p-tb",
        "form[action*='search']",
    ]:
        for el in soup.select(sel):
            el.decompose()

    # 6. Remove login elements
    for sel in [
        "#pt-login", "#pt-createaccount", "#pt-logout",
        ".mw-portlet-personal", "#p-personal",
        "li[id^='pt-']", ".right-off-canvas-menu",
    ]:
        for el in soup.select(sel):
            el.decompose()

    for a in soup.find_all("a", href="#"):
        text = a.get_text(strip=True)
        if text in ("链入页面", "相关更改", "特殊页面", "登录", ""):
            parent = a.parent
            (parent if parent and parent.name in ("li", "span") else a).decompose()

    # 7. Fix skins/ and resources/ relative paths (pages are in pages/ subdir)
    html_str = str(soup)
    html_str = re.sub(r'src="(skins/)', r'src="../\1', html_str)
    html_str = re.sub(r'src="(resources/)', r'src="../\1', html_str)
    soup = BeautifulSoup(html_str, "html.parser")

    # 8. Fix 剧本 nav link fragment
    for a in soup.find_all("a", href=HOME_HASH):
        if a.get_text(strip=True) == "剧本":
            a["href"] = HOME_HASH + "#官方剧本"

    # 9. Wire search + inject script
    body = soup.find("body")
    if body:
        body.append(BeautifulSoup(SEARCH_SCRIPT, "html.parser"))

    return str(soup)


# ---------------------------------------------------------------------------
# Search index
# ---------------------------------------------------------------------------

def build_search_index():
    index = []
    for f in PAGES_DIR.glob("*.html"):
        soup = BeautifulSoup(f.read_text(encoding="utf-8"), "html.parser")
        title_tag = soup.find("title")
        title = re.sub(r"\s*[-–—]\s*钟楼百科.*$", "",
                       title_tag.text.strip() if title_tag else f.stem).strip()
        content_el = soup.select_one("#mw-content-text, .mw-body-content, #content")
        text = (content_el.get_text(" ", strip=True) if content_el
                else soup.get_text(" ", strip=True))[:500]
        index.append({"id": f.name, "title": title, "body": text})

    (MIRROR / "search_index.json").write_text(
        json.dumps(index, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Search index: {len(index)} entries")
    return index


# ---------------------------------------------------------------------------
# Redirect index
# ---------------------------------------------------------------------------

def make_redirect_index():
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta http-equiv="refresh" content="0; url=pages/{HOME_HASH}">
  <title>钟楼百科</title>
</head>
<body><p>正在跳转… <a href="pages/{HOME_HASH}">点击这里</a></p></body>
</html>"""
    (MIRROR / "index.html").write_text(html, encoding="utf-8")
