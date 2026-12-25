"""Polite HTTP: one identifying User-Agent, timeouts, gzip, size cap."""
import gzip
import json
import urllib.request

UA = "FitMapIndia/1.0 (personal event map; refreshes at most every few hours)"
MAX_BYTES = 8 * 1024 * 1024


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"response from {url} is larger than {MAX_BYTES} bytes")
        if r.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
        charset = r.headers.get_content_charset() or "utf-8"
    return data.decode(charset, errors="replace")


def get_json(url, timeout=25):
    return json.loads(get(url, timeout))
