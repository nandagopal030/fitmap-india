"""Luma city pages - community fitness events (run clubs, group rides, swims, workouts).

Luma's public city pages (luma.com/mumbai ...) embed schema.org Event data with the event name,
start time, exact coordinates and organiser. Most Luma events are tech meetups, so only events whose
name clearly says run / ride / swim / walk / workout are kept.
"""
import json
import re
import time

from ..model import make_event, today
from ..geo import locate

NAME = "luma"
TITLE = "Luma community events (run clubs, rides)"
HOME = "https://luma.com/"
CITIES = ["mumbai", "bengaluru", "delhi", "hyderabad", "chennai", "pune", "kolkata", "ahmedabad",
          "gurugram", "goa", "jaipur", "kochi", "chandigarh", "indore", "noida"]

FIT = re.compile(r"\brun club\b|\brunning\b|\bruns?\b(?= ?(club|crew|&|and|with|session|social|\d))|\b\d+ ?k\b|community run|"
                 r"long run|group run|\bjog|marathon|cycl|\bride\b|\brides\b|\bbike\b|\bswim|triathlon|hyrox|"
                 r"\bwalk(ing|athon)?\b|workout|bootcamp|fitness|\byoga\b|pilates|calisthenics|\bhike\b", re.I)
NOT_FIT = re.compile(r"\bai\b|\bagents?\b|hackathon|\bllm|crypto|bitcoin|blockchain|startup|pitch|demo day|"
                     r"developer|devs?\b|product|founders? (meet|mixer)|investor|web3|cloud|data|design|coding|"
                     r"\brun (your|a|the|10|\d+ ai)", re.I)


def fetch():
    from .http import get
    out, seen, ok = [], set(), 0
    now = today().isoformat()
    for city in CITIES:
        try:
            page = get(f"https://luma.com/{city}")
            ok += 1
        except Exception:
            continue
        for ev in _events(page):
            name = " ".join((ev.get("name") or "").split())
            url = ev.get("url") or ""
            start = (ev.get("startDate") or "")[:10]
            if not name or url in seen or start < now or not FIT.search(name) or NOT_FIT.search(name):
                continue
            seen.add(url)
            loc = ev.get("location") or {}
            if isinstance(loc, list):
                loc = loc[0] if loc else {}
            addr = loc.get("address") or {}
            place = (addr.get("addressLocality") if isinstance(addr, dict) else "") or loc.get("name") or city
            org = ev.get("organizer") or []
            org = (org[0] if isinstance(org, list) and org else org) or {}
            e = make_event(source=NAME, name=name, city=place, when=_date(start), url=url or HOME,
                           organiser=org.get("name", "") if isinstance(org, dict) else "",
                           note="Community event on Luma - register there", extra_tags=["community"],
                           source_url=f"https://luma.com/{city}")
            geo = loc.get("geo") or {}
            if e["lat"] is None and geo.get("latitude"):         # Luma gives exact coordinates: use the city
                near = locate(city)
                e.update({"city": near["city"], "state": near["state"], "lat": near["lat"], "lon": near["lon"]})
            out.append(e)
        time.sleep(0.4)
    if not ok:
        raise RuntimeError("no Luma city page could be loaded")
    return out


def _events(page):
    found = []
    for blk in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(blk)
        except ValueError:
            continue
        stack = [data]
        while stack:
            x = stack.pop()
            if isinstance(x, list):
                stack.extend(x)
            elif isinstance(x, dict):
                t = x.get("@type")
                if t == "Event" or (isinstance(t, list) and "Event" in t):
                    found.append(x)
                stack.extend(v for v in x.values() if isinstance(v, (list, dict)))
    return found


def _date(iso):
    from datetime import date
    try:
        return date.fromisoformat(iso)
    except ValueError:
        return None
