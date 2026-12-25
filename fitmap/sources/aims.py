"""AIMS (Association of International Marathons and Distance Races) - its public calendar feed.

Every race in it is an AIMS member race: certified courses with accurate distances. The feed is
worldwide; only races in India are kept.
"""
from . import ical
from ..geo import city_in_text
from ..model import make_event, today

NAME = "aims"
TITLE = "AIMS certified races (calendar feed)"
HOME = "https://aims-worldrunning.org/calendar.html"
FEED = "https://aims-worldrunning.org/events.ics"


def fetch():
    from .http import get
    items = ical.parse(get(FEED, timeout=40))
    if not items:
        raise ValueError("AIMS feed had no events")
    out, now = [], today()
    for it in items:
        if "india" not in it["location"].lower() or it["start"] < now:
            continue
        place = it["location"].rsplit(",", 1)[0].strip()
        if place.lower() == "india":
            place = city_in_text(it["summary"], min_pop=20000) or ""     # from the race name only
        out.append(make_event(
            source=NAME, name=it["summary"], city=place, when=it["start"],
            url=it["url"] or HOME, sport="running", note="AIMS member race (certified course)",
            extra_tags=["certified"], source_url=HOME,
        ))
    return out
