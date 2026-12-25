"""FitMap India - local server.

    python server.py                 # serves http://127.0.0.1:8770 and opens it in your browser
    python server.py --no-browser --port 8771

Serves ./public, plus:
    GET  /api/events     merged snapshot of every source (served from cache, refreshed in background)
    POST /api/refresh    re-fetch every source now (needs header X-FitMap: 1)
"""
import argparse
import json
import logging
import mimetypes
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from fitmap.store import Store

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
DEFAULT_PORT = 8770
APP_ID = "fitmap-india-v1"

mimetypes.add_type("application/geo+json", ".geojson")
mimetypes.add_type("text/javascript", ".js")
log = logging.getLogger("fitmap")
STORE = None


class Handler(BaseHTTPRequestHandler):
    server_version = "FitMap/1.0"

    def log_message(self, fmt, *args):          # quiet access log; errors still logged
        pass

    # ---- guards: only this machine, only our own page (blocks DNS-rebinding / cross-site posts)
    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _origin_ok(self):
        origin = self.headers.get("Origin")
        return origin is None or urlparse(origin).hostname in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype="application/json; charset=utf-8", cache="no-store"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        path = urlparse(self.path).path
        if path == "/api/ping":
            return self._send(200, {"app": APP_ID})
        if path == "/api/events":
            return self._send(200, STORE.snapshot())
        return self._static(path)

    def do_POST(self):
        if not (self._host_ok() and self._origin_ok() and self.headers.get("X-FitMap") == "1"):
            return self._send(403, {"error": "forbidden"})
        if urlparse(self.path).path == "/api/refresh":
            started = not STORE.refreshing
            STORE.refresh_in_background(force=True)
            return self._send(202, {"started": started})
        return self._send(404, {"error": "not found"})

    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (PUBLIC / rel).resolve()
        if PUBLIC not in target.parents or not target.is_file():
            return self._send(404, "not found", "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith(("json", "javascript")):
            ctype += "; charset=utf-8"
        cache = "max-age=86400" if "/vendor/" in path or path.endswith(".geojson") else "no-cache"
        return self._send(200, target.read_bytes(), ctype, cache)


def already_running(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5) as s:
            s.sendall(b"GET /api/ping HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
            return APP_ID.encode() in s.recv(4096)
    except OSError:
        return False


def main():
    global STORE
    ap = argparse.ArgumentParser(description="FitMap India local server")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    if already_running(args.port):
        url = f"http://127.0.0.1:{args.port}/"
        print(f"FitMap India is already running - opening {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return

    STORE = Store()
    STORE.loop_forever()                      # fetches stale sources now, then keeps them fresh
    server = None
    for port in range(args.port, args.port + 10):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if not server:
        sys.exit(f"No free port between {args.port} and {args.port + 9}")
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"\n  FitMap India is running at {url}\n  Close this window (or press Ctrl+C) to stop.\n")
    if not args.no_browser:
        threading.Timer(0.6, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
