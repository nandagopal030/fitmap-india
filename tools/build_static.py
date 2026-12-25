"""Build the static website: fetch every source, write _site/ (public/ + data/events.json).

    python tools/build_static.py [--previous https://<user>.github.io/<repo>/data/events.json]

Used by the GitHub Actions workflow every 6 hours. With --previous, a source that fails this time
keeps the events it had in the last published copy, so the live site never loses data.
"""
import argparse
import hashlib
import json
import re
import logging
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fitmap import store as store_mod  # noqa: E402
from fitmap.sources import ALL  # noqa: E402

SITE = ROOT / "_site"


def seed_from_previous(url):
    """Turn the last published snapshot back into per-source cache entries (as fallbacks)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FitMapIndia-build"})
        snap = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    except Exception as e:
        logging.warning("no previous snapshot (%s) - starting fresh", e)
        return
    per = {}
    for e in snap.get("events", []):
        per.setdefault(e["source"], []).append(e)
    cache = {"sources": {s.NAME: {"ok": True, "fetchedAt": 0, "events": per.get(s.NAME, []), "error": ""} for s in ALL}}
    store_mod.CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    logging.info("seeded fallbacks from previous snapshot: %d events", len(snap.get("events", [])))
    try:                                   # registration checks from last time, so pages aren't re-read every 6 h
        reg_url = url.rsplit("/", 1)[0] + "/regstatus.json"
        req = urllib.request.Request(reg_url, headers={"User-Agent": "FitMapIndia-build"})
        store_mod.REG_CACHE.write_text(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"), encoding="utf-8")
    except Exception as e:
        logging.info("no previous registration checks (%s)", e)


def stamp_assets(site):
    """GitHub Pages lets browsers cache files for 10 minutes. Give the CSS and every JS module a ?v=<content hash>
    so a phone that opens the site right after a deploy gets the new files, never a mix of old and new."""
    files = sorted([site / "index.html", site / "styles.css", *(site / "js").glob("*.js")])
    v = hashlib.sha1(b"".join(f.read_bytes() for f in files)).hexdigest()[:10]
    html = (site / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="styles.css"', f'href="styles.css?v={v}"').replace('src="js/app.js"', f'src="js/app.js?v={v}"')
    (site / "index.html").write_text(html, encoding="utf-8")
    for js in (site / "js").glob("*.js"):
        code = js.read_text(encoding="utf-8")
        js.write_text(re.sub(r'(from\s+"\./[\w-]+\.js)"', rf'\1?v={v}"', code), encoding="utf-8")
    logging.info("assets stamped ?v=%s", v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--previous", help="URL of the currently published data/events.json")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.previous:
        seed_from_previous(args.previous)

    st = store_mod.Store()
    st.refresh(force=True)
    snap = st.snapshot()
    snap["refreshing"] = False
    failed = [s["id"] for s in snap["sources"] if s["ok"] is False]
    if not snap["events"]:
        sys.exit("no events at all - refusing to publish an empty site")

    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(ROOT / "public", SITE)
    (SITE / "data" / "events.json").write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if store_mod.REG_CACHE.exists():
        shutil.copy(store_mod.REG_CACHE, SITE / "data" / "regstatus.json")
    stamp_assets(SITE)
    (SITE / ".nojekyll").write_text("", encoding="utf-8")     # serve files as they are
    logging.info("built %s: %d events, failed sources: %s", SITE, len(snap["events"]), failed or "none")


if __name__ == "__main__":
    main()
