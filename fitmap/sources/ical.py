"""Tiny iCalendar (.ics) reader - enough for public event feeds (Meetup, Luma, AIMS, Alpha Racing)."""
import re
from datetime import date


def _unescape(v):
    return (v.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",")
             .replace("\\;", ";").replace("\\\\", "\\").strip())


def parse(text):
    """Returns a list of {summary, start (date), location, description, url, uid}."""
    text = re.sub(r"\r?\n[ \t]", "", text)                 # unfold continuation lines
    events = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        block = re.sub(r"BEGIN:VALARM.*?END:VALARM", "", block, flags=re.S)
        props = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            name = key.split(";")[0].upper()
            props.setdefault(name, value)
        m = re.match(r"(\d{4})(\d{2})(\d{2})", props.get("DTSTART", ""))
        if not m:
            continue
        try:
            start = date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            continue
        desc = _unescape(props.get("DESCRIPTION", ""))
        url = props.get("URL", "").strip()
        if not url:
            u = re.search(r"https?://\S+", desc)
            url = u.group(0).rstrip(").,") if u else ""
        events.append({
            "summary": _unescape(props.get("SUMMARY", "")),
            "start": start,
            "location": _unescape(props.get("LOCATION", "")),
            "description": desc,
            "url": url,
            "uid": props.get("UID", "").strip(),
        })
    return events
