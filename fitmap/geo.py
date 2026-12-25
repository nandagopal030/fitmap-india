"""City name -> (city, state, lat, lon), using the GeoNames lookup built by tools/build_geo.py."""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Spellings used by organisers that GeoNames does not know (keys are normalised).
ALIASES = {
    "delhi ncr": "delhi", "ncr": "delhi", "new delhi": "delhi",
    "bengaluru": "bangalore", "gurugram": "gurgaon", "calicut": "kozhikode",
    "panjim": "panaji", "pondicherry": "puducherry", "trivandrum": "thiruvananthapuram",
    "vijaywada": "vijayawada", "baroda": "vadodara", "belgaum": "belagavi",
    "mysore": "mysuru", "trichy": "tiruchirappalli", "amdavad": "ahmedabad",
    "chhatrapati sambhajinagar": "aurangabad", "hubballi": "hubli", "kochi": "cochin",
    "secunderabad": "hyderabad", "goa": "panaji", "north goa": "panaji", "south goa": "margao",
    "amravati mh": "amravati", "leh ladakh": "leh", "karimnagar area": "karimnagar",
    "mangalore": "mangaluru", "dehrahun": "dehradun", "ankleshwar": "anklesvar", "ankaleshwar": "anklesvar",
    "vizag": "visakhapatnam", "tamilnadu": "tamil nadu", "dombivali": "dombivli", "bodh gaya": "bodhgaya",
}
VIRTUAL = {"anywhere", "virtual", "online", "your city"}
NATIONWIDE = {"india", "pan india", "all india", "across india", "nationwide"}
FILLER = {"village", "city", "district", "area", "town", "nagar", "road", "beach", "lake", "fort", "the", "and",
          "stadium", "sector", "complex", "colony", "ground", "grounds", "park", "garden", "campus", "school",
          "college", "university", "club", "sports", "near", "market", "station", "cantt", "east", "west",
          "north", "south", "main", "phase", "layout", "block", "society", "resort", "hotel", "mall"}

# Source state names -> names used on the map (geoBoundaries).
STATE_FIX = {
    "jammu and kashmir": "Jammu & Kashmir", "andaman and nicobar islands": "Andaman & Nicobar",
    "andaman and nicobar": "Andaman & Nicobar", "orissa": "Odisha", "pondicherry": "Puducherry",
    "nct of delhi": "Delhi", "new delhi": "Delhi", "delhi ncr": "Delhi", "uttaranchal": "Uttarakhand",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b\d{6}\b", " ", s)                      # Indian PIN codes ("Ladakh 194101")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


@lru_cache(maxsize=1)
def _index():
    cities = json.loads((ROOT / "data" / "cities.json").read_text(encoding="utf-8"))
    by_key = {}
    for c in cities:                       # already sorted biggest first
        for k in c["keys"]:
            by_key.setdefault(k, []).append(c)
    # A place whose own name is the key beats one that only lists it as an alternate name
    # (GeoNames lists "Visakhapatnam" as an alternate name of a village with a bigger population).
    for key, cands in by_key.items():
        own = [c for c in cands if norm(c["name"]) == key and c["pop"] >= 0.1 * cands[0]["pop"]]
        if own and own[0] is not cands[0]:
            cands.remove(own[0]); cands.insert(0, own[0])
    states = {norm(c["state"]): c["state"] for c in cities if c["state"]}
    return by_key, states


@lru_cache(maxsize=1)
def _localities():
    path = ROOT / "data" / "localities.json"
    if not path.exists():
        return [], {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc["metros"], doc["loc"]


def _metro_for(keys, state):
    """A neighbourhood name -> its metro, only when that is unambiguous."""
    metros, loc = _localities()
    for key in keys:
        cands = [metros[i] for i in loc.get(key, [])]
        if state:
            cands = [m for m in cands if m["state"] == state]
        if len({m["name"] for m in cands}) == 1:
            return cands[0]
    return None


def canonical_state(name):
    n = norm(name)
    if not n:
        return None
    if n in STATE_FIX:
        return STATE_FIX[n]
    return _index()[1].get(n)


def _pick(cands, state, exact):
    if not cands:
        return None
    if state:
        same = [c for c in cands if c["state"] == state]
        if same:
            return same[0]
        # The source's state disagrees. Trust the source, unless this is the exact name of a
        # metro (sources sometimes mislabel "Bengaluru, Tamil Nadu"); never for partial words.
        return cands[0] if exact and cands[0]["pop"] >= 500000 else None
    return cands[0]


@lru_cache(maxsize=4096)
def locate(city, state=None):
    """Returns {"city", "state", "lat", "lon", "virtual"} - lat/lon None when the place is unknown."""
    by_key, _ = _index()
    st = canonical_state(state) if state else None
    if not st:   # "Ladakh 194101" / "..., Tamilnadu": a state named in the text still tells us the state
        st = next((canonical_state(x) for x in re.split(r"[,/(]", city or "") if canonical_state(x)), None)
    n = norm(city)
    if n in NATIONWIDE:
        return {"city": "Across India", "state": None, "lat": None, "lon": None, "virtual": False, "area": ""}
    if not n or n in VIRTUAL:
        return {"city": "Virtual" if n in VIRTUAL else "", "state": st, "lat": None, "lon": None,
                "virtual": n in VIRTUAL, "area": ""}
    exact = [ALIASES.get(n, n), n]      # aliases first: they fix GeoNames oddities
    # "Venue, Area, City, State": the city is usually near the end, so try parts from the last one back
    parts = [norm(x) for x in reversed(re.split(r"[,/(]", city)) if norm(x) and not canonical_state(x)]
    words = [w for w in n.split() if w not in FILLER and len(w) > 2 and not w.isdigit()]
    partial = [ALIASES.get(x, x) for x in parts] + [" ".join(words)] + [ALIASES.get(w, w) for w in words if len(w) >= 4]
    for key in dict.fromkeys(t for t in exact + partial if t):
        hit = _pick(by_key.get(key), st, key in exact)
        if hit:
            return {"city": _display(city, hit), "state": hit["state"], "lat": hit["lat"], "lon": hit["lon"],
                    "virtual": False, "area": ""}
    m = _metro_for([k for k in dict.fromkeys(exact + partial) if k], st)
    if m:   # "Gachibowli" -> Hyderabad, keeping the area name for the event card
        return {"city": _display(city, m), "state": m["state"], "lat": m["lat"], "lon": m["lon"],
                "virtual": False, "area": city.strip()}
    return {"city": city.strip(), "state": st, "lat": None, "lon": None, "virtual": False, "area": ""}


def _display(raw, hit):
    """One name per place, so "Bangalore" and "Bengaluru" events land on the same bubble."""
    return DISPLAY.get(hit["name"], hit["name"])


DISPLAY = {"Bangalore": "Bengaluru", "Mysore": "Mysuru", "Cochin": "Kochi", "Calicut": "Kozhikode",
           "Trivandrum": "Thiruvananthapuram", "Pondicherry": "Puducherry", "Gurgaon": "Gurugram",
           "Panjim": "Panaji"}


def city_in_text(text, min_pop=100000):
    """Finds a known city named inside free text ('Tata Mumbai Marathon' -> 'Mumbai').
    Only towns of at least `min_pop` people count, so ordinary words never match a village."""
    by_key, _ = _index()
    words = norm(text).split()
    best = None
    for n in (3, 2, 1):
        for i in range(len(words) - n + 1):
            key = " ".join(words[i:i + n])
            key = ALIASES.get(key, key)
            if len(key) < 4:
                continue
            c = (by_key.get(key) or [None])[0]
            if c and c["pop"] >= min_pop and (best is None or c["pop"] > best["pop"]):
                best = c
    return DISPLAY.get(best["name"], best["name"]) if best else None
