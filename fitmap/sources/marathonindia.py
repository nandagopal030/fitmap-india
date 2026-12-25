"""Marathon India open race calendar (github.com/IndianRunners/marathonindia).

Running-first calendar (also walks, trail, ultras, a few triathlons and community rides), collected
from organisers' pages, AIMS / World Athletics, indiarunning.com, district.in and others, refreshed
by its maintainers every 8 hours. Every race links to the organiser's own page.
"""
from ..model import make_event, parse_date

NAME = "marathonindia"
TITLE = "Marathon India calendar"
HOME = "https://github.com/IndianRunners/marathonindia"
URL = "https://raw.githubusercontent.com/IndianRunners/marathonindia/main/races.json"


def fetch():
    from .http import get_json
    races = get_json(URL)
    if not isinstance(races, list) or not races:
        raise ValueError("races.json is empty or not a list")
    events = []
    for r in races:
        if not r.get("name") or not r.get("url"):
            continue
        text = r.get("dateText") or ""
        when = parse_date(text)
        if when and "last edition" in text.lower():
            # "1 Nov 2026 (last edition)" is the previous edition: the next date is not announced
            when, label = None, f"Next date TBA (last edition {when:%d %b %Y})"
        else:
            label = "" if when else _clean(text)
        events.append(make_event(
            source=NAME, name=r["name"], city=r.get("city") or "", state=r.get("state") or None,
            when=when, date_text=label,
            distances=r.get("distances") or [], url=r["url"], note=r.get("note") or "",
            source_url=HOME, checked=r.get("lastChecked") or "",
            extra_tags=["certified"] if _certified(r.get("certification")) else [],
        ))
    return events


def _clean(text):
    t = text.replace("Next edition date not announced", "").replace("Date to be announced", "").strip()
    return t or "Date to be announced"


def _certified(c):
    c = (c or "").lower()
    return any(k in c for k in ("aims", "wa label", "wa course", "itra")) and "not " not in c[:6]
