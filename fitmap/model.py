"""The one event shape every source is turned into."""
import hashlib
import re
from datetime import date, datetime

from .classify import classify
from .geo import locate

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_DATE = re.compile(r"(\d{1,2})\s*[- ]\s*([A-Za-z]{3})[a-z]*\s*[- ,]\s*(\d{4})")


def parse_date(text):
    """'15 Nov 2026', '09-Jan-2027', '2027-01-09' -> date or None."""
    if not text:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))
        m = _DATE.search(text)
        if m and m[2].lower() in MONTHS:
            return date(int(m[3]), MONTHS[m[2].lower()], int(m[1]))
    except ValueError:
        return None
    return None


def make_event(*, source, name, city, state=None, when=None, date_text="", distances=(), url, note="",
               sport=None, extra_tags=(), organiser="", source_url="", checked=""):
    """Returns the normalised event dict. `when` is a date or None (= date to be announced)."""
    place = locate(city or "", state or None)
    sp, tags = classify(name, distances, note, sport, city or "")
    tags = sorted(set(tags) | set(extra_tags) | ({"virtual"} if place["virtual"] else set()))
    key = f"{source}|{name}|{when}|{place['city']}".lower()
    return {
        "id": hashlib.sha1(key.encode()).hexdigest()[:12],
        "name": " ".join(name.split()),
        "sport": sp,
        "tags": tags,
        "date": when.isoformat() if when else None,
        "dateText": date_text.strip() or (when.strftime("%d %b %Y") if when else "Date to be announced"),
        "city": place["city"],
        "area": place.get("area", ""),
        "state": place["state"],
        "lat": place["lat"],
        "lon": place["lon"],
        "distances": [d for d in distances if d and d.lower() != "community ride"],
        "url": url,
        "organiser": organiser,
        "note": note,
        "source": source,
        "sourceUrl": source_url,
        "checked": checked,
    }


def today():
    return datetime.now().date()
