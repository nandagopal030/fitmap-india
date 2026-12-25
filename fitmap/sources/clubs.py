"""Club calendars: any public iCal feed of a running / cycling / swimming / fitness club.

The list lives in data/club-calendars.json - add a club by adding its calendar link:
  Meetup group  -> https://www.meetup.com/<group-name>/events/ical/
  Luma calendar -> https://api.lu.ma/ics/get?entity=calendar&id=cal-XXXX
  Google Calendar (public) -> the "Public address in iCal format" from the calendar's settings
Club sessions repeat every week, so only the next few weeks are shown, at most a few per session.
"""
import json
import re
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path

from . import ical
from ..model import make_event, today

NAME = "clubs"
TITLE = "Club calendars (data/club-calendars.json)"
HOME = ""
FILE = Path(__file__).resolve().parents[2] / "data" / "club-calendars.json"
WINDOW_DAYS = 45          # weekly club sessions: show the next ~6 weeks
PER_SESSION = 4           # ...and at most this many dates of the same session


def fetch():
    from .http import get
    if not FILE.exists():
        return []
    clubs = [c for c in json.loads(FILE.read_text(encoding="utf-8")).get("clubs", []) if c.get("ics") and c.get("on", True)]
    out, failures = [], []
    now = today()
    until = now + timedelta(days=WINDOW_DAYS)
    for club in clubs:
        try:
            items = ical.parse(get(club["ics"]))
        except Exception as e:
            failures.append(f"{club['name']}: {e}")
            continue
        seen = Counter()
        for it in sorted(items, key=lambda x: x["start"]):
            if not (now <= it["start"] <= until) or not it["summary"]:
                continue
            key = it["summary"].lower()
            seen[key] += 1
            if seen[key] > PER_SESSION:
                continue
            place = _place(it["location"]) or club.get("city", "")
            ev = make_event(
                source=NAME, name=_name(it["summary"], club["name"]), city=place, state=club.get("state"),
                when=it["start"], url=it["url"] or club.get("page") or club["ics"],
                sport=club.get("sport"), organiser=club["name"], note=club.get("note", "Club session"),
                extra_tags=["community", *club.get("tags", [])], source_url=club.get("page", ""),
            )
            if ev["lat"] is None and club.get("city"):         # venue unknown -> the club's city
                ev.update({k: v for k, v in make_event(source=NAME, name=ev["name"], city=club["city"],
                          state=club.get("state"), url=ev["url"]).items() if k in ("city", "state", "lat", "lon")})
            out.append(ev)
        time.sleep(0.3)
    if failures and not out:
        raise RuntimeError("; ".join(failures)[:300])
    return out


def _place(loc):
    """Meetup: 'Lalbagh West Gate (Lalbagh West Gate, Bangalore, India)' -> 'Lalbagh West Gate, Bangalore'."""
    loc = re.sub(r",?\s*India\)?$", "", loc or "").replace("(", ", ").strip(" ,)")
    return loc


def _name(summary, club):
    s = " ".join(summary.split())
    return s if s.lower() != club.lower() else f"{club} - group session"
