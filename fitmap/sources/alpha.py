"""Alpha Racing Solution - an Indian race-registration platform (runs, cyclothons, sea swims, triathlons).

https://alpharacingsolution.com/race/upcoming lists every upcoming race and links a calendar file
(/race/ics/<id>) for each one, which carries the date, city and event page.
"""
import re
import time

from . import ical
from ..model import make_event, today

NAME = "alpha"
TITLE = "Alpha Racing Solution (race registrations)"
HOME = "https://alpharacingsolution.com/race/upcoming"
BASE = "https://alpharacingsolution.com"


def fetch():
    from .http import get
    page = get(HOME)
    ids = sorted(set(re.findall(r"/race/ics/(\d+)", page)), key=int)
    if not ids:
        raise ValueError("no races found on the upcoming page")
    out, now = [], today()
    for rid in ids:
        try:
            items = ical.parse(get(f"{BASE}/race/ics/{rid}"))
        except Exception:
            continue                                   # one broken race file never sinks the rest
        for it in items:
            if it["start"] < now:
                continue
            closes = re.search(r"Registration closes:\s*([^\n]+)", it["description"])
            out.append(make_event(
                source=NAME, name=_title(it["summary"]), city=it["location"], when=it["start"],
                url=it["url"] or f"{BASE}/race/upcoming", organiser="",
                note=f"Registration closes {closes.group(1).strip()}" if closes else "",
                source_url=HOME,
            ))
        time.sleep(0.25)                              # polite: ~20 small files per refresh
    return out


def _title(s):
    """'EKAL RUN PUNE MARATHON EDITION 4' -> 'Ekal Run Pune Marathon Edition 4' (keeps mixed-case names)."""
    if s.isupper():
        small = {"of", "the", "and", "for", "by", "in", "on", "at"}
        words = s.lower().split()
        return " ".join(w if (i and w in small) else (w.upper() if len(w) <= 3 and w in {"hm", "km", "iim", "vrg", "itf"} else w.capitalize())
                        for i, w in enumerate(words))
    return s
