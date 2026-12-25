"""Audax India Randonneurs (AIR) - the official brevet (BRM) calendar for India.

The yearly calendar page is a table: one row per organising club (city + club name), one column
per month, cells like "9 - 200" (day - distance in km). Cells with a link are open for registration
and link to the event page; the rest link to the calendar.
"""
import html
import re

from ..model import make_event, today
from datetime import date

NAME = "audax"
TITLE = "Audax India Randonneurs (brevets)"
HOME = "https://www.audaxindia.in/"
CAL = "https://www.audaxindia.in/events-ec-{year}"

BRM = {200, 300, 400, 600, 1000, 1200}
# rows whose city name is ambiguous without a state
STATE_HINT = {"amaravati": "Andhra Pradesh", "amravati mh": "Maharashtra", "leh ladakh": "Ladakh"}

_ROW = re.compile(r'<td[^>]*width="19%"[^>]*>\s*<strong>(.*?)</strong>(?:<br\s*/?>)?(.*?)</td>(.*?)</tr>', re.S | re.I)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)
_ITEM = re.compile(r"(?:<a\s+href='([^']+)'[^>]*>)?\s*(\d{1,2})\s*-\s*([A-Za-z]+|\d+)\s*(?:</a>)?", re.I)


def fetch():
    from .http import get
    now = today()
    events, errors = [], []
    for year in (now.year, now.year + 1):
        try:
            page = get(CAL.format(year=year))
        except Exception as e:  # next year's calendar may not exist yet
            errors.append(f"{year}: {e}")
            continue
        events += parse(page, year)
    if not events and errors:
        raise RuntimeError("; ".join(errors))
    return events


def parse(page, year):
    from ..geo import norm
    out = []
    for city, club, cells_html in _ROW.findall(page):
        city = html.unescape(re.sub(r"<[^>]+>", "", city)).strip()
        club = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", club)).split())
        if norm(city) in ("india", ""):
            continue                                   # national/virtual row
        cells = _CELL.findall(cells_html)[:12]         # Jan..Dec, then a summary column
        for month, cell in enumerate(cells, 1):
            for href, day, dist in _ITEM.findall(cell.replace("<br />", "\n")):
                try:
                    when = date(year, month, int(day))
                except ValueError:
                    continue
                kind, label = _kind(dist)
                url = (HOME + href.lstrip("/")) if href else CAL.format(year=year)
                place = city.split(",")[0].split(" - ")[0].strip()
                out.append(make_event(
                    source=NAME, name=f"{place} {label}", city=city, state=STATE_HINT.get(norm(city)),
                    when=when, distances=[f"{dist} km"] if dist.isdigit() else [],
                    url=url, organiser=club, sport="cycling", extra_tags=["brevet", kind],
                    note="Registration open on AIR" if href else "Listed on the AIR calendar - registration opens closer to the date",
                    source_url=CAL.format(year=year),
                ))
    return out


def _kind(dist):
    if dist.isdigit():
        km = int(dist)
        return ("brm", f"{km} km BRM") if km in BRM else ("bp", f"{km} km Brevet Populaire")
    d = dist.lower()
    if d.startswith("fl"):
        return "fleche", "Flèche (24h team brevet)"
    return "brevet", f"{dist} brevet"
