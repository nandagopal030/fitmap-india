"""Hand-checked events from data/curated-events.json - for sports with no open feed
(swimming, triathlon, training camps, free sessions). Add an entry only after checking the
organiser's own page, and put that page in "url".

Entry fields: name, date ("YYYY-MM-DD" or null), city, state, url (required);
optional: sport, distances, organiser, note, tags, checked,
          repeat: "weekly" - the event happens every week from "date" on (the next 4 dates are shown).
"""
import json
from pathlib import Path

from datetime import timedelta

from ..model import make_event, parse_date, today

NAME = "curated"
TITLE = "Hand-checked list (data/curated-events.json)"
HOME = ""
FILE = Path(__file__).resolve().parents[2] / "data" / "curated-events.json"


def fetch():
    if not FILE.exists():
        return []
    doc = json.loads(FILE.read_text(encoding="utf-8"))
    events = []
    for e in doc.get("events", []):
        if not (e.get("name") and e.get("url") and e.get("city")):
            continue
        for when in _dates(e):
            events.append(make_event(
                source=NAME, name=e["name"], city=e["city"], state=e.get("state"),
                when=when, distances=e.get("distances") or [],
                url=e["url"], note=e.get("note") or "", sport=e.get("sport"),
                extra_tags=e.get("tags") or [], organiser=e.get("organiser") or "",
                source_url=e.get("source") or e["url"], checked=e.get("checked") or "",
            ))
    return events


def _dates(e):
    first = parse_date(e.get("date") or "")
    if e.get("repeat") != "weekly" or not first:
        return [first]
    d, now = first, today()
    while d < now:
        d += timedelta(days=7)
    return [d + timedelta(days=7 * i) for i in range(4)]
