"""One-time build step: turns the raw downloads in ./raw into small files the app uses.

    python tools/build_geo.py

Inputs (downloaded once, see README):
  raw/geoboundaries/IND-ADM1.geojson   states & UTs   (geoBoundaries / DataMeet, CC BY 2.5 IN)
  raw/geonames/cities1000.zip          places >1000 people (GeoNames, CC BY 4.0)
  raw/geonames/IN.zip                  every named place in India (GeoNames, CC BY 4.0)
Outputs:
  public/data/india-states.geojson     simplified map for the browser + a colour index per state
  data/cities.json                     city -> state, lat, lon lookup for the server
  data/localities.json                 neighbourhood -> nearest metro (Malad -> Mumbai)
"""
import csv
import io
import json
import math
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
TOLERANCE = 0.02       # degrees (~2 km): invisible at country scale, keeps the browser file small
N_COLOURS = 6           # neighbouring states never share a colour (greedy graph colouring)


# ---------------------------------------------------------------- geometry helpers
def rdp(points, eps):
    """Ramer-Douglas-Peucker line simplification (iterative)."""
    if len(points) < 5:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = points[a], points[b]
        dx, dy = x2 - x1, y2 - y1
        norm = math.hypot(dx, dy) or 1e-12
        best, idx = 0.0, -1
        for i in range(a + 1, b):
            x0, y0 = points[i]
            d = abs(dy * x0 - dx * y0 + x2 * y1 - y2 * x1) / norm
            if d > best:
                best, idx = d, i
        if best > eps and idx > 0:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(points, keep) if k]


def signed_area(ring):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:])) / 2


def rdp_ring(ring, eps):
    """A closed ring starts and ends on the same point, which RDP cannot use as a baseline:
    split it at the vertex farthest from the start and simplify both halves."""
    x0, y0 = ring[0]
    m = max(range(len(ring)), key=lambda i: (ring[i][0] - x0) ** 2 + (ring[i][1] - y0) ** 2)
    if m in (0, len(ring) - 1):
        return ring
    return rdp(ring[: m + 1], eps)[:-1] + rdp(ring[m:], eps)


def prepare_ring(ring, exterior):
    simple = rdp_ring(ring, TOLERANCE)
    if len(simple) < 4:          # tiny islands: keep them, just rounded
        simple = ring
    simple = [[round(x, 3), round(y, 3)] for x, y in simple]
    if simple[0] != simple[-1]:
        simple.append(simple[0])
    # D3 wants exterior rings clockwise (negative planar area), holes counter-clockwise.
    a = signed_area(simple)
    if (exterior and a > 0) or (not exterior and a < 0):
        simple.reverse()
    return simple


def polygons_of(geom):
    return geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]


def point_in_ring(x, y, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


# ---------------------------------------------------------------- states
def adjacency(src_features):
    """Two states touch if they share at least 2 boundary vertices (rounded to ~1 km)."""
    owners = {}
    for i, f in enumerate(src_features):
        for poly in polygons_of(f["geometry"]):
            for x, y in poly[0]:
                owners.setdefault((round(x, 2), round(y, 2)), set()).add(i)
    shared = {}
    for s in owners.values():
        if len(s) > 1:
            for a in s:
                for b in s:
                    if a < b:
                        shared[(a, b)] = shared.get((a, b), 0) + 1
    adj = {i: set() for i in range(len(src_features))}
    for (a, b), n in shared.items():
        if n >= 2:
            adj[a].add(b); adj[b].add(a)
    return adj


def colour_states(adj):
    order = sorted(adj, key=lambda i: -len(adj[i]))          # Welsh-Powell: busiest first
    colour = {}
    for i in order:
        used = {colour[j] for j in adj[i] if j in colour}
        colour[i] = next(c for c in range(N_COLOURS) if c not in used)
    return colour


def build_states():
    src = json.loads((RAW / "geoboundaries" / "IND-ADM1.geojson").read_text(encoding="utf-8"))
    adj = adjacency(src["features"])
    colour = colour_states(adj)
    features = []
    for i, f in enumerate(src["features"]):
        name = f["properties"]["shapeName"]
        polys = polygons_of(f["geometry"])
        biggest = max(abs(signed_area(p[0])) for p in polys)
        keep_min = min(0.002, biggest * 0.02)               # drop specks, but keep island UTs
        out_polys = []
        for poly in polys:
            if abs(signed_area(poly[0])) < keep_min:
                continue
            out_polys.append([prepare_ring(r, k == 0) for k, r in enumerate(poly)])
        features.append({"type": "Feature",
                         "properties": {"name": name, "ci": colour[i],
                                        "neighbours": sorted(src["features"][j]["properties"]["shapeName"] for j in adj[i])},
                         "geometry": {"type": "MultiPolygon", "coordinates": out_polys}})
    out = ROOT / "public" / "data" / "india-states.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")), encoding="utf-8")
    print(f"states: {len(features)} -> {out} ({out.stat().st_size // 1024} KB), colours used: {len(set(colour.values()))}")
    return features


# ---------------------------------------------------------------- cities
def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())


def build_cities(states):
    # bounding boxes speed up point-in-polygon
    index = []
    for f in states:
        rings = [poly[0] for poly in f["geometry"]["coordinates"]]
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        index.append((f["properties"]["name"], rings, (min(xs), min(ys), max(xs), max(ys))))

    def state_at(lon, lat):
        for name, rings, (x0, y0, x1, y1) in index:
            if x0 <= lon <= x1 and y0 <= lat <= y1 and any(point_in_ring(lon, lat, r) for r in rings):
                return name
        return None

    def nearest_state(lon, lat):  # coastal towns can fall just outside a simplified coastline
        best, name_best = 1e9, None
        for name, rings, _ in index:
            for r in rings:
                for x, y in r[:: max(1, len(r) // 200)]:
                    d = (x - lon) ** 2 + (y - lat) ** 2
                    if d < best:
                        best, name_best = d, name
        return name_best

    cities = []
    with zipfile.ZipFile(RAW / "geonames" / "cities1000.zip") as z:
        with z.open("cities1000.txt") as fh:
            for row in csv.reader(io.TextIOWrapper(fh, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
                if row[8] != "IN":
                    continue
                lat, lon, pop = float(row[4]), float(row[5]), int(row[14] or 0)
                alts = {a for a in row[3].split(",") if a and a.isascii() and len(a) < 40}
                cities.append({
                    "name": row[2] or row[1], "lat": round(lat, 4), "lon": round(lon, 4), "pop": pop,
                    "state": state_at(lon, lat) or nearest_state(lon, lat),
                    "keys": sorted({norm(row[1]), norm(row[2]), *map(norm, alts)} - {""}),
                })
    # districts ("Raigad", "Leh Ladakh"): last resort, at the district's centre, so pop 0 sorts them last
    known = {k for c in cities for k in c["keys"]}
    with zipfile.ZipFile(RAW / "geonames" / "IN.zip") as z:
        with z.open("IN.txt") as fh:
            for row in csv.reader(io.TextIOWrapper(fh, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
                if row[7] != "ADM2":
                    continue
                name = re.sub(r"\s+(district|division)$", "", row[2] or row[1], flags=re.I)
                keys = {norm(name)} - known - {""}
                if not keys:
                    continue
                lat, lon = float(row[4]), float(row[5])
                cities.append({"name": name, "lat": round(lat, 4), "lon": round(lon, 4), "pop": 0,
                               "state": state_at(lon, lat) or nearest_state(lon, lat), "keys": sorted(keys)})
    cities.sort(key=lambda c: -c["pop"])   # when names clash, the bigger city wins
    out = ROOT / "data" / "cities.json"
    out.write_text(json.dumps(cities, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"cities: {len(cities)} -> {out} ({out.stat().st_size // 1024} KB)")
    return cities


METRO_POP = 300000      # neighbourhoods are snapped to the nearest city at least this big ...
METRO_KM = 30           # ... within this distance
LOCALITY_CODES = {"PPL", "PPLX", "PPLL", "LCTY", "AREA", "PPLQ"}


def build_localities(cities):
    """Neighbourhood / village name -> the metro it belongs to ("Gachibowli" -> Hyderabad).
    Only used when an organiser's place name is not a known town."""
    metros = []                      # biggest first; a "city" within 30 km of a bigger one is its suburb
    for c in cities:
        if c["pop"] < METRO_POP:
            break
        if all(math.hypot((m["lat"] - c["lat"]) * 111, (m["lon"] - c["lon"]) * 111 * math.cos(math.radians(c["lat"]))) > 30
               for m in metros):
            metros.append(c)
    grid = {}
    for i, m in enumerate(metros):
        grid.setdefault((int(m["lat"]), int(m["lon"])), []).append(i)

    def nearest(lat, lon):
        best, bi = METRO_KM, None
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for i in grid.get((int(lat) + dy, int(lon) + dx), ()):
                    m = metros[i]
                    km = math.hypot((m["lat"] - lat) * 111, (m["lon"] - lon) * 111 * math.cos(math.radians(lat)))
                    if km < best:
                        best, bi = km, i
        return bi

    loc = {}
    with zipfile.ZipFile(RAW / "geonames" / "IN.zip") as z:
        with z.open("IN.txt") as fh:
            for row in csv.reader(io.TextIOWrapper(fh, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
                if row[7] not in LOCALITY_CODES:
                    continue
                i = nearest(float(row[4]), float(row[5]))
                if i is None:
                    continue
                for k in {norm(row[1]), norm(row[2])} - {""}:
                    if len(k) >= 4:
                        loc.setdefault(k, set()).add(i)
    out = ROOT / "data" / "localities.json"
    doc = {"metros": [{"name": m["name"], "state": m["state"], "lat": m["lat"], "lon": m["lon"]} for m in metros],
           "loc": {k: sorted(v) for k, v in loc.items()}}
    out.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    print(f"localities: {len(loc)} names around {len(metros)} metros -> {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    st = build_states()
    build_localities(build_cities(st))
    sys.exit(0)
