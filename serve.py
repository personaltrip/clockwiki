#!/usr/bin/env python3
"""
Static mirror server with load.php proxy.
Usage: python3 serve.py [port]
"""
import hashlib
import http.server
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
MIRROR = Path(__file__).parent / "mirror"
LOAD_PHP_CACHE = MIRROR / "assets" / "_loadphp"
LOAD_PHP_CACHE.mkdir(exist_ok=True)

ORIGIN = "https://clocktower-wiki.gstonegames.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; WikiMirror/1.0)"}


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(MIRROR), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/load.php":
            self._serve_load_php(parsed.query)
        else:
            super().do_GET()

    def _serve_load_php(self, query: str):
        cache_key = hashlib.md5(query.encode()).hexdigest()
        # Guess content type from query
        if "only=styles" in query:
            cache_file = LOAD_PHP_CACHE / (cache_key + ".css")
            content_type = "text/css; charset=utf-8"
        else:
            cache_file = LOAD_PHP_CACHE / (cache_key + ".js")
            content_type = "application/javascript; charset=utf-8"

        if not cache_file.exists():
            url = f"{ORIGIN}/load.php?{query}"
            try:
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = resp.read()
                cache_file.write_bytes(data)
                print(f"  [load.php] fetched {len(data)}B -> {cache_file.name}")
            except Exception as e:
                print(f"  [load.php] fetch failed: {e}")
                self.send_error(502, f"Upstream error: {e}")
                return

        data = cache_file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        # Suppress 200s for assets to reduce noise
        if args and str(args[1]) != "200":
            super().log_message(fmt, *args)


if __name__ == "__main__":
    os.chdir(MIRROR)
    with http.server.ThreadingHTTPServer(("", PORT), Handler) as httpd:
        print(f"Serving mirror at http://localhost:{PORT}")
        print(f"load.php requests will be proxied from {ORIGIN}")
        httpd.serve_forever()
