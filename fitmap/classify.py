"""Sport + tags for an event, from its name, distances and notes. Rules only - nothing is guessed
beyond what the words say, and every rule is listed here so it can be checked."""
import re

SPORTS = ["running", "cycling", "triathlon", "swimming", "walking", "other"]

# Order matters: a "Swim-Run Aquathlon" is triathlon-family, a "Cyclothon" is cycling.
_SPORT_RULES = [
    ("triathlon", r"tri(athlon)?\b|ironman|duathlon|aquathlon|swimrun|5150|70\.3|multisport"),
    ("swimming", r"\bswim|open[- ]water|aquathon|sea swim|lake swim|swimathon"),
    ("cycling", r"cycl|\bbike|\bride\b|\brides\b|brevet|\bbrm\b|randonn|gran ?fondo|velo|criterium|mtb|tour de|grand tour|cyclothon"),
    ("walking", r"walk(athon)?\b|walkathon|trek(king)?\b"),
]

_KM = re.compile(r"(\d+(?:\.\d+)?)\s*k(?:m)?\b", re.I)


def km_of(d):
    d = d.strip().lower()
    if d in ("full", "marathon", "fm"):
        return 42.195
    if d in ("half", "hm", "half marathon"):
        return 21.0975
    m = _KM.fullmatch(d.replace(" ", "")) or _KM.search(d)
    return float(m.group(1)) if m else None


def classify(name, distances=(), note="", sport_hint=None, city=""):
    text = f"{name} {note}".lower()
    sport = sport_hint
    if not sport:
        sport = next((s for s, rx in _SPORT_RULES if re.search(rx, name.lower())), "running")
    kms = [k for k in (km_of(d) for d in distances) if k]
    dl = " ".join(distances).lower()
    tags = set()
    if sport == "running":
        if any(abs(k - 42.195) < 0.6 for k in kms) or re.search(r"\bfull\b", dl) or re.search(r"(?<!half )\bmarathon\b", name.lower()) and not kms:
            tags.add("marathon")
        if any(abs(k - 21.1) < 0.6 for k in kms) or "half" in dl or "half marathon" in name.lower():
            tags.add("half")
        if any(k >= 9.5 and k <= 10.5 for k in kms):
            tags.add("10k")
        if any(k <= 5.5 for k in kms):
            tags.add("5k")
        if any(k > 43 for k in kms) or "ultra" in text:
            tags.add("ultra")
        if re.search(r"trail|sky ?run|mountain|hill run|forest run", text):
            tags.add("trail")
    if sport == "running" and (any(k >= 75 for k in kms) or re.search(
            r"hell ?race|extreme|frozen|khardung|la ultra|death|deadly|beast|brutal|24 ?h(ou)?rs?|backyard|stage race", text)):
        tags.add("extreme")
    if re.search(r"\bkids?\b|junior|children|\bchild\b|school|mini marathon", text):
        tags.add("kids")
    if re.search(r"women|\bher\b|pinkathon|ladies|\bshe\b", text):
        tags.add("women")
    if re.search(r"night|midnight|moonlight|after ?dark", text):
        tags.add("night")
    if "community ride" in dl or re.search(r"not a timed race|community run|social run|run club|group run|meetup|coffee", text):
        tags.add("community")
    if re.search(r"free (entry|registration|event|session|for all)|no (entry )?fee|registration is free|\bfree\b.*\bsession", text):
        tags.add("free")
    if re.search(r"training|bootcamp|clinic|workshop|\bcamp\b|coaching|practice", text):
        tags.add("training")
    if "ironman" in text:
        tags.add("ironman")
    if re.search(r"virtual|anywhere|on your own", f"{text} {city.lower()}"):
        tags.add("virtual")
    return sport, sorted(tags)
