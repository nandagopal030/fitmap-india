"""Is registration still open? Read it off the organiser's own event page - only when the page says so.

No source lists registration status, so for events in the next REG_WINDOW_DAYS this looks at the
event's own link, politely (robots.txt, one request per site at a time, results cached for a day):

  * schema.org Event data (JSON-LD) that ticketing sites publish: offers.availability = SoldOut /
    OutOfStock, or an offers.validThrough (sales end) that has passed -> "closed";
    a validThrough within the next week -> "closing" (with the date)
  * plain page text that clearly says so: "registrations closed", "sold out", "entries are full"

Anything less certain gives no label at all: the site never guesses that a race is open or closed.
"""
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

from .model import parse_date
from .sources.http import UA, get

log = logging.getLogger("fitmap")

REG_WINDOW_DAYS = 60            # only events this close are worth checking
MAX_CHECKS = 320                # per run, so one refresh stays a few minutes long
TTL = 24 * 3600                 # a page is looked at again after a day ...
TTL_SOON = 12 * 3600            # ... or half a day once the event is within two weeks
PER_SITE_GAP = 1.2              # seconds between two requests to the same site
SKIP_HOSTS = ("ironman.com", "timeoutdoors.com", "intervals.icu", "github.com", "meetup.com",
              "instagram.com", "facebook.com", "whatsapp.com", "chat.whatsapp.com")

_LD = re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
_TAGS = re.compile(r"<!--.*?-->|<(script|style|noscript|template)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)   # comments hide old "closed" banners
_CLOSED = re.compile(
    r"(?<!early bird )(?<!early-bird )(?<!early bird )"
    r"\b(?:registrations?|entries|bookings?|sign[- ]?ups?)\s+(?:are\s+|is\s+|has\s+|have\s+)?(?:now\s+)?(?:been\s+)?(?:officially\s+)?"
    r"(?:closed|full)\b|\bsold[\s-]*out\b|\bregistrations?\s+(?:is\s+|are\s+)?over\b", re.I)
_SOFT = re.compile(r"early[\s-]*bird|spot registration|on[\s-]*spot|category|slot|(?:until|till|before|or)\s+(?:it\s+(?:is\s+)?)?(?:sold|full)", re.I)
_DATED = re.compile(r"\b(?:online\s+)?registrations?\s+(?:will\s+)?(?:close[sd]?|closing|end[sd]?|ended)\s+(?:on|by)\s*:?\s*"
                    r"(\d{1,2}(?:st|nd|rd|th)?[\s-]+[A-Za-z]{3,9}[\s,-]+\d{4}|\d{4}-\d{2}-\d{2})", re.I)
_NAME_STOP = {"the", "and", "run", "race", "marathon", "half", "full", "edition", "km", "brm", "2026", "2027", "2028", "india",
              "ultra", "trail", "challenge", "series", "season", "presents", "powered", "by", "of", "for", "with", "new"}


def update(events, cache, today=None):
    """Check due pages; returns the new cache {url: {"status", "why", "until", "checked"}}."""
    today = today or date.today()
    now = time.time()
    horizon = (today + timedelta(days=REG_WINDOW_DAYS)).isoformat()
    due, keep, names = {}, {}, {}
    for e in events:
        url, d = e.get("url") or "", e.get("date")
        if not url.startswith("http") or not d or not (today.isoformat() <= d <= horizon):
            continue
        host = urlparse(url).hostname or ""
        if any(host == h or host.endswith("." + h) for h in SKIP_HOSTS):
            continue
        prev = cache.get(url)
        ttl = TTL_SOON if d <= (today + timedelta(days=14)).isoformat() else TTL
        if prev and now - prev.get("checked", 0) < ttl:
            keep[url] = prev
        else:
            due.setdefault(url, d)
            names.setdefault(url, (e.get("name", ""), e.get("city", "")))
    urls = sorted(due, key=due.get)[:MAX_CHECKS]            # soonest races first
    by_host = {}
    for u in urls:
        by_host.setdefault(urlparse(u).hostname, []).append(u)
    results, lock = {}, threading.Lock()

    def work(host, items):
        robots = _robots(items[0])
        for i, u in enumerate(items):
            if robots and not robots.can_fetch(UA, u):
                r = {"status": "", "why": "robots", "checked": now}
            else:
                if i:
                    time.sleep(PER_SITE_GAP)
                r = check_url(u, today, *names.get(u, ("", "")))
            with lock:
                results[u] = r

    started = time.time()
    with ThreadPoolExecutor(max_workers=8) as pool:
        for host, items in by_host.items():
            pool.submit(work, host, items)
    closed = sum(1 for r in results.values() if r["status"] == "closed")
    log.info("registration check: %d pages in %.0fs, %d closed, %d reused", len(results), time.time() - started, closed, len(keep))
    return {**keep, **results}


def check_url(url, today, name="", city=""):
    try:
        html = get(url, timeout=12)[:900_000]
    except Exception as e:
        return {"status": "", "why": f"unreachable: {type(e).__name__}", "checked": time.time()}
    return {**read_status(html, today, name, city), "checked": time.time()}


def read_status(html, today, name="", city=""):
    """-> {"status": "closed"|"closing"|"", "why": str, "until": "YYYY-MM-DD"|""}"""
    for block in _LD.findall(html):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        for offer in _offers(data):
            avail = str(offer.get("availability") or "").lower()
            if any(k in avail for k in ("soldout", "outofstock", "discontinued")):
                return {"status": "closed", "why": "Sold out on the organiser's page", "until": ""}
            end = _day(offer.get("validThrough"))
            if end and end < today:
                return {"status": "closed", "why": "Ticket sales ended on the organiser's page", "until": end.isoformat()}
            if end and end <= today + timedelta(days=7):
                return {"status": "closing", "why": "Organiser's page: sales end soon", "until": end.isoformat()}
    text = " ".join(_TAGS.sub(" ", html).split())
    m = _DATED.search(text)                 # "Registration closed on: 25-Dec-2026" - the page gives the exact date
    if m:
        end = parse_date(re.sub(r"(\d)(st|nd|rd|th)", r"\1", m.group(1)))
        past_tense = re.search(r"closed|ended", m.group(0), re.I)
        if end and (end < today or (end == today and past_tense)):
            return {"status": "closed", "why": f"Organiser's page: registration closed on {end:%d %b %Y}", "until": end.isoformat()}
        if end and end <= today + timedelta(days=7):
            return {"status": "closing", "why": f"Organiser's page: registration closes {end:%d %b %Y}", "until": end.isoformat()}
        if end:
            return {"status": "", "why": "", "until": ""}      # closes later: open for now
    for m in _CLOSED.finditer(text):
        around = text[max(0, m.start() - 40): m.end() + 25]
        if _SOFT.search(around):          # "early bird registrations closed", "10K category full": not the whole race
            continue
        if name and not _names_near(text, m, name, city):   # a page listing many events: the banner may be another one's
            continue
        return {"status": "closed", "why": f"Organiser's page says “{m.group(0).strip()}”", "until": ""}
    return {"status": "", "why": "", "until": ""}


def _names_near(text, m, name, city="", reach=220):
    skip = _NAME_STOP | set(re.findall(r"[a-z]{3,}", city.lower()))      # the city alone doesn't identify the race
    words = [w for w in re.findall(r"[a-z]{3,}", name.lower()) if w not in skip]
    if not words:
        return True
    near = text[max(0, m.start() - reach): m.end() + reach].lower()
    return any(re.search(rf"\b{re.escape(w)}", near) for w in words)


def _offers(data):
    """Every offer in a JSON-LD blob that belongs to an Event (any nesting, @graph, lists)."""
    stack = [data]
    while stack:
        x = stack.pop()
        if isinstance(x, list):
            stack.extend(x)
        elif isinstance(x, dict):
            t = x.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(isinstance(t, str) and t.endswith("Event") for t in types):
                o = x.get("offers")
                yield from (o if isinstance(o, list) else [o] if isinstance(o, dict) else [])
            stack.extend(v for k, v in x.items() if k in ("@graph", "subEvent", "event", "itemListElement", "item"))


def _day(v):
    if not isinstance(v, str) or len(v) < 10:
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return (d.astimezone(timezone(timedelta(hours=5, minutes=30))) if d.tzinfo else d).date()
    except ValueError:
        try:
            return date.fromisoformat(v[:10])
        except ValueError:
            return None


_robots_cache, _robots_lock = {}, threading.Lock()


def _robots(url):
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    with _robots_lock:
        if base in _robots_cache:
            return _robots_cache[base]
    rp = urllib.robotparser.RobotFileParser()
    try:
        txt = get(base + "/robots.txt", timeout=8)
        rp.parse(txt.splitlines())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):         # robots.txt itself is forbidden: treat the whole site as off-limits
            rp.disallow_all = True
        else:
            rp = None                    # no robots.txt: nothing is disallowed
    except Exception:
        rp = None
    with _robots_lock:
        _robots_cache[base] = rp
    return rp


def apply(events, cache):
    """Copies of the events, with "reg" added where a page gave a clear answer."""
    out = []
    for e in events:
        r = cache.get(e.get("url") or "")
        if r and r.get("status"):
            e = {**e, "reg": {"status": r["status"], "why": r.get("why", ""), "until": r.get("until", ""),
                              "checked": datetime.fromtimestamp(r["checked"], timezone.utc).isoformat(timespec="minutes")}}
        out.append(e)
    return out
