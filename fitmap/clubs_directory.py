"""The Clubs directory: local clubs a newcomer can join, for every activity.

Built from three places, merged (one entry per club and city):
  data/clubs.json           hand-checked clubs with a public link (website / Meetup / Strava / Facebook)
  data/club-calendars.json  clubs with a calendar feed - these also show their upcoming sessions
  Audax brevet clubs        every organising club on the AIR brevet calendar (taken from its events)
"""
import hashlib
import json
from pathlib import Path

from .geo import locate, norm

ROOT = Path(__file__).resolve().parent.parent
AIR_CAL = "https://www.audaxindia.in/"


def _load(name, key):
    try:
        return json.loads((ROOT / "data" / name).read_text(encoding="utf-8")).get(key, [])
    except (OSError, ValueError):
        return []


def build(events):
    """events: the merged event list (used for Audax clubs and upcoming-session counts)."""
    from .model import today
    now = today().isoformat()
    sessions = {}
    for e in events:
        if e.get("organiser") and e.get("date") and e["date"] >= now:
            sessions[norm(e["organiser"])] = sessions.get(norm(e["organiser"]), 0) + 1

    raw = []
    for c in _load("club-calendars.json", "clubs"):
        raw.append({"name": c["name"], "sport": c.get("sport") or "other", "city": c.get("city", ""),
                    "state": c.get("state"), "url": c.get("page") or c["ics"],
                    "kind": "Club with a public calendar", "source": "club calendar"})
    for c in _load("clubs.json", "clubs"):
        if c.get("name") and c.get("url"):
            raw.append({**c, "source": "directory"})
    seen_air = set()
    for e in events:                                     # Audax: organiser + city of their brevets
        if e.get("source") == "audax" and e.get("organiser"):
            key = (norm(e["organiser"]), e["city"])
            if key in seen_air:
                continue
            seen_air.add(key)
            raw.append({"name": e["organiser"], "sport": "cycling", "city": e["city"], "state": e["state"],
                        "url": AIR_CAL, "kind": "Randonneuring club (Audax India brevets)", "source": "audax"})

    clubs, seen = [], set()
    for c in raw:
        place = locate(c.get("city", ""), c.get("state"))
        key = (norm(c["name"]), place["city"])
        if key in seen:
            continue
        seen.add(key)
        clubs.append({
            "id": hashlib.sha1(f"{key}".encode()).hexdigest()[:12],
            "name": c["name"], "sport": c.get("sport") or "other", "kind": c.get("kind", ""),
            "city": place["city"], "state": place["state"], "lat": place["lat"], "lon": place["lon"],
            "url": c["url"], "source": c["source"], "sessions": sessions.get(norm(c["name"]), 0),
        })
    clubs.sort(key=lambda c: (-c["sessions"], c["name"].lower()))
    return clubs
