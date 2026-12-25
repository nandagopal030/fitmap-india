"""Fetches every source, keeps each source's last good result on disk, serves one merged snapshot."""
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import clubs_directory, regstatus
from .geo import norm
from .sources import ALL

log = logging.getLogger("fitmap")
ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "events-cache.json"
REG_CACHE = ROOT / "data" / "regstatus-cache.json"
REFRESH_SECONDS = 6 * 3600          # the running calendar itself updates every 8 h


class Store:
    def __init__(self):
        self._lock = threading.Lock()
        self._refreshing = threading.Lock()
        self._per_source = self._load()
        self._reg = self._load_reg()
        self._snapshot = self._merge()

    # ---------------------------------------------------------------- disk
    def _load(self):
        try:
            return json.loads(CACHE.read_text(encoding="utf-8")).get("sources", {})
        except (OSError, ValueError):
            return {}

    def _load_reg(self):
        try:
            return json.loads(REG_CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self):
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"sources": self._per_source}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, CACHE)

    # ---------------------------------------------------------------- refresh
    def refresh(self, force=False):
        """Fetch sources that are stale (or all, with force). Returns False if a refresh is already running."""
        if not self._refreshing.acquire(blocking=False):
            return False
        try:
            for src in ALL:
                prev = self._per_source.get(src.NAME, {})
                if not force and time.time() - prev.get("fetchedAt", 0) < REFRESH_SECONDS and prev.get("ok"):
                    continue
                started = time.time()
                try:
                    events = src.fetch()
                    entry = {"ok": True, "fetchedAt": time.time(), "events": events, "error": ""}
                    log.info("%s: %d events in %.1fs", src.NAME, len(events), time.time() - started)
                except Exception as e:                          # keep the last good events
                    log.warning("%s failed: %s", src.NAME, e)
                    entry = {**prev, "ok": False, "error": f"{type(e).__name__}: {e}"[:300],
                             "failedAt": time.time(), "events": prev.get("events", [])}
                with self._lock:
                    self._per_source[src.NAME] = entry
                    self._snapshot = self._merge()
                    self._save()
            try:                                          # then: is registration still open? (cached per page)
                reg = regstatus.update(self._snapshot["events"], self._reg)
                with self._lock:
                    self._reg = reg
                    self._snapshot = self._merge()
                tmp = REG_CACHE.with_suffix(".tmp")
                tmp.write_text(json.dumps(reg), encoding="utf-8")
                os.replace(tmp, REG_CACHE)
            except Exception as e:                        # never let this break the event data
                log.warning("registration check failed: %s", e)
            return True
        finally:
            self._refreshing.release()

    def refresh_in_background(self, force=False):
        threading.Thread(target=self.refresh, kwargs={"force": force}, daemon=True).start()

    def loop_forever(self):
        def run():
            while True:
                self.refresh()
                time.sleep(15 * 60)          # cheap check; refresh() only fetches stale sources
        threading.Thread(target=run, daemon=True, name="refresher").start()

    @property
    def refreshing(self):
        return self._refreshing.locked()

    # ---------------------------------------------------------------- snapshot
    def _merge(self):
        events, by_slot = [], {}
        for src in ALL:                                  # ALL order = priority when two sources list one event
            for e in self._per_source.get(src.NAME, {}).get("events", []):
                slot = (e["date"] or "tba", norm(e["city"]))
                words = _words(e["name"])
                if any(_same(words, w) for w in by_slot.get(slot, [])):
                    continue                             # same race, same day, same city: listed already
                by_slot.setdefault(slot, []).append(words)
                events.append(e)
        events.sort(key=lambda e: (e["date"] is None, e["date"] or "", e["name"]))
        events = regstatus.apply(events, getattr(self, "_reg", {}))
        sources = []
        for src in ALL:
            s = self._per_source.get(src.NAME, {})
            sources.append({"id": src.NAME, "title": src.TITLE, "home": src.HOME, "ok": s.get("ok"),
                            "count": len(s.get("events", [])), "error": s.get("error", ""),
                            "fetchedAt": _iso(s.get("fetchedAt"))})
        return {"generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "sources": sources, "events": events, "clubs": clubs_directory.build(events)}

    def snapshot(self):
        with self._lock:
            return {**self._snapshot, "refreshing": self.refreshing}


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds") if t else None


_STOP = {"the", "and", "of", "run", "race", "marathon", "half", "edition", "presents", "powered", "by", "india", "2026", "2027", "2028"}


def _words(name):
    return {w for w in norm(name).split() if w not in _STOP and not w.isdigit()}


def _same(a, b):
    """Names mostly overlap ('Tata Mumbai Marathon' vs 'TATA Mumbai Marathon 2027')."""
    if not a or not b:
        return a == b
    return len(a & b) / len(a | b) >= 0.75            # "Keralam ITF Triathlon" != "Keralam ITF Aquathlon"
