"""Indian Triathlon Federation (ITF) - the official national event calendar.

Each race on https://www.triathlonindia.com/events/event-calendar is a card:
<a href="/event/<slug>"> <h3>Name</h3> <span>Upcoming|Register</span> <p>YYYY-MM-DD – YYYY-MM-DD · Venue</p> </a>
"""
import html
import re

from ..model import make_event, parse_date

NAME = "itf"
TITLE = "Indian Triathlon Federation calendar"
HOME = "https://www.triathlonindia.com/events/event-calendar"
BASE = "https://www.triathlonindia.com"

_CARD = re.compile(r'<a[^>]+href="(/event/[^"]+)"[^>]*>(.*?)</a>', re.S)


def fetch():
    from .http import get
    page = get(HOME)
    events = parse(page)
    if not events and "/event/" in page:
        raise ValueError("calendar page changed - no race cards could be read")
    return events


def parse(page):
    out, seen = [], set()
    for href, inner in _CARD.findall(page):
        name = _text(re.search(r"<h3[^>]*>(.*?)</h3>", inner, re.S))
        line = _text(re.search(r"<p[^>]*>(.*?)</p>", inner, re.S))
        status = _text(re.search(r"<span[^>]*>(.*?)</span>", inner, re.S))
        if not name or href in seen:
            continue
        seen.add(href)
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", line)
        venue = line.split("·", 1)[1].strip() if "·" in line else ""
        lower = name.lower()
        sport = "swimming" if "swim" in lower and "triathlon" not in lower else "triathlon"
        note = f"{status} · " if status else ""
        if len(dates) > 1 and dates[1] != dates[0]:
            note += f"{dates[0]} to {dates[1]} · "
        out.append(make_event(
            source=NAME, name=name, city=venue, when=parse_date(dates[0]) if dates else None,
            url=BASE + href, sport=sport, organiser="Indian Triathlon Federation",
            note=(note + "ITF-sanctioned race (needs an ITF-PIN membership)").strip(" ·"),
            extra_tags=["certified"], source_url=HOME,
        ))
    return out


def _text(m):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).split()) if m else ""
