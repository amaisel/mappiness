#!/usr/bin/env python3
"""Build docs/data/mappiness.geojson from NYC Open Data.

Pulls a handful of "happiness ingredients" per ZIP code (MODZCTA) from the
NYC Open Data Socrata API, aggregates them server-side, and joins them onto
simplified ZIP boundaries. Standard library only, so `python3 pipeline/build.py`
is all it takes.

Raw API responses are cached in pipeline/.cache/; pass --refresh to refetch.
"""

import argparse
import datetime as dt
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request

import access

NYC_API = "https://data.cityofnewyork.us/resource"
NYS_API = "https://data.ny.gov/resource"
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".cache")
OUT = os.path.join(HERE, "..", "docs", "data", "mappiness.geojson")

DATASETS = {
    "zips": "pri4-ifjk",  # Modified Zip Code Tabulation Areas (MODZCTA)
    "trees": "uvpi-gqnh",  # 2015 Street Tree Census - Tree Data
    "dogs": "nu7n-tubp",  # NYC Dog Licensing Dataset
    "food": "43nn-pn8j",  # DOHMH Restaurant Inspection Results
    "311": "erm2-nwe9",  # 311 Service Requests from 2010 to Present
    "parks": "enfh-gkve",  # Parks Properties
}
SUBWAY = "39hk-dx4f"  # MTA Subway Stations (data.ny.gov), includes Staten Island Railway

# Park types people can actually spend an afternoon in. Leaves out parkway
# margins, traffic triangles, malls, strips, lots and other non-destinations.
PARK_TYPES = [
    "Flagship Park", "Community Park", "Neighborhood Park", "Nature Area",
    "Playground", "Jointly Operated Playground", "Recreational Field/Courts",
    "Waterfront Facility", "Historic House Park", "Garden",
]
MIN_PARK_ACRES = 1


def soql(dataset, fmt="json", refresh=False, api=NYC_API, **params):
    """Run a SoQL query, caching the response on disk."""
    query = urllib.parse.urlencode({f"${k}": v for k, v in params.items()})
    url = f"{api}/{dataset}.{fmt}?{query}"
    key = f"{dataset}-{abs(hash_str(url)):x}.{fmt}"
    path = os.path.join(CACHE, key)
    if not refresh and os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    headers = {"User-Agent": "mappiness/1.0"}
    if os.environ.get("SOCRATA_APP_TOKEN"):
        headers["X-App-Token"] = os.environ["SOCRATA_APP_TOKEN"]
    for attempt in range(4):
        try:
            print(f"  GET {dataset} {params.get('where', '')[:70]}", file=sys.stderr)
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=600) as r:
                body = r.read()
            break
        except Exception as e:  # network hiccups and Socrata timeouts
            if attempt == 3:
                raise
            print(f"    retrying after {e}", file=sys.stderr)
            time.sleep(2 ** (attempt + 1))
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "wb") as f:
        f.write(body)
    return json.loads(body)


def hash_str(s):
    # Stable across runs, unlike hash().
    h = 1469598103934665603
    for ch in s.encode():
        h = ((h ^ ch) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def grouped(dataset, zip_field, select, where=None, refresh=False):
    params = {"select": f"{zip_field} as zip, {select} as n", "group": zip_field, "limit": 50000}
    if where:
        params["where"] = where
    return {r["zip"]: float(r["n"]) for r in soql(dataset, refresh=refresh, **params) if r.get("zip")}


# --- geometry -------------------------------------------------------------

def simplify(points, tol):
    """Douglas-Peucker on a list of [lon, lat]."""
    if len(points) < 4:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = points[a], points[b]
        dx, dy = x2 - x1, y2 - y1
        norm = math.hypot(dx, dy)
        best, idx = 0.0, None
        for i in range(a + 1, b):
            x, y = points[i]
            # Closed rings start and end on the same point; fall back to point distance.
            d = abs(dy * (x - x1) - dx * (y - y1)) / norm if norm else math.hypot(x - x1, y - y1)
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(points, keep) if k]


def ring_area_km2(ring):
    # Equirectangular projection around NYC's latitude is plenty accurate here.
    kx = 111.32 * math.cos(math.radians(40.7))
    ky = 110.57
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        s += (x1 * kx) * (y2 * ky) - (x2 * kx) * (y1 * ky)
    return abs(s) / 2


def shrink_geometry(geom, tol=0.00015):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    out, area = [], 0.0
    for poly in polys:
        rings = []
        for i, ring in enumerate(poly):
            r = [[round(x, 5), round(y, 5)] for x, y in simplify(ring, tol)]
            if len(r) >= 4:
                rings.append(r)
                area += ring_area_km2(ring) * (1 if i == 0 else -1)
        if rings:
            out.append(rings)
    return {"type": "MultiPolygon", "coordinates": out}, area


# --- build ----------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="ignore the cache and refetch everything")
    ap.add_argument("--end", default=None, help="end of the 12-month 311 window, YYYY-MM-DD (default: first of this month)")
    args = ap.parse_args()
    rf = args.refresh

    today = dt.date.today()
    end = dt.date.fromisoformat(args.end) if args.end else today.replace(day=1)
    start = end.replace(year=end.year - 1)
    window = f"created_date >= '{start}' AND created_date < '{end}'"

    print("Fetching ZIP boundaries…", file=sys.stderr)
    zips = soql(DATASETS["zips"], fmt="geojson", refresh=rf, limit=500)

    print("Fetching street trees…", file=sys.stderr)
    trees = grouped(DATASETS["trees"], "zipcode", "count(*)", "status = 'Alive'", rf)
    # Every tree is tagged with its neighborhood, so the neighborhood holding the
    # most trees in a ZIP makes a good human-readable name for it.
    hoods = {}
    for r in soql(DATASETS["trees"], refresh=rf, select="zipcode, nta_name, count(*) as n",
                  group="zipcode, nta_name", limit=50000):
        if r.get("zipcode") and r.get("nta_name"):
            hoods.setdefault(r["zipcode"], {})[r["nta_name"]] = float(r["n"])

    print("Fetching dog licenses…", file=sys.stderr)
    year = soql(DATASETS["dogs"], refresh=rf, select="max(extract_year) as y")[0]["y"]
    dogs = grouped(DATASETS["dogs"], "zipcode", "count(*)",
                   f"extract_year = '{year}' AND licenseexpireddate >= '{today}'", rf)

    print("Fetching restaurants…", file=sys.stderr)
    food = grouped(DATASETS["food"], "zipcode", "count(distinct camis)", None, rf)
    grade_a = grouped(DATASETS["food"], "zipcode", "count(distinct camis)", "grade = 'A'", rf)

    print(f"Fetching 311 complaints {start} → {end} (slow)…", file=sys.stderr)
    noise_where = f"{window} AND starts_with(complaint_type, 'Noise')"
    noise_calls = grouped(DATASETS["311"], "incident_zip", "count(*)", noise_where, rf)
    noise_addrs = grouped(DATASETS["311"], "incident_zip", "count(distinct incident_address)", noise_where, rf)
    rats = grouped(DATASETS["311"], "incident_zip", "count(*)", f"{window} AND complaint_type = 'Rodent'", rf)

    print("Fetching parks and subway stations…", file=sys.stderr)
    types = ", ".join(f"'{t}'" for t in PARK_TYPES)
    parks = soql(DATASETS["parks"], fmt="geojson", refresh=rf, select="gispropnum, typecategory, acres, multipolygon",
                 where=f"typecategory in ({types}) AND acres >= {MIN_PARK_ACRES}", limit=50000)
    stations = soql(SUBWAY, refresh=rf, api=NYS_API, select="stop_name, gtfs_longitude, gtfs_latitude", limit=5000)

    print("Measuring park and subway access on a 50 m grid…", file=sys.stderr)
    real_zips = [f for f in zips["features"] if f["properties"]["modzcta"] != "99999" and f.get("geometry")]
    reach = access.zip_access(
        real_zips,
        [access.multipolygon(f["geometry"]) for f in parks["features"] if f.get("geometry")],
        [(float(s["gtfs_longitude"]), float(s["gtfs_latitude"])) for s in stations],
    )

    features = []
    for f in zips["features"]:
        p = f["properties"]
        if p["modzcta"] == "99999" or not f.get("geometry"):
            continue
        members = [z.strip() for z in p["zcta"].split(",")]
        total = lambda d: sum(d.get(z, 0) for z in members)  # noqa: E731
        pop = int(float(p["pop_est"]))
        geom, area = shrink_geometry(f["geometry"])
        per_k = lambda n: round(1000 * n / pop, 2) if pop >= 500 else None  # noqa: E731
        n_food = total(food)
        acc = reach.get(p["modzcta"], {})
        votes = {}
        for z in members:
            for hood, n in hoods.get(z, {}).items():
                votes[hood] = votes.get(hood, 0) + n
        features.append({
            "type": "Feature",
            "properties": {
                "zip": p["modzcta"],
                "label": p["label"],
                "name": max(votes, key=votes.get) if votes else None,
                "pop": pop,
                "area_km2": round(area, 2),
                # raw counts
                "trees": int(total(trees)),
                "dogs": int(total(dogs)),
                "restaurants": int(n_food),
                "grade_a": int(total(grade_a)),
                "noise_calls": int(total(noise_calls)),
                "noise_addresses": int(total(noise_addrs)),
                "rat_calls": int(total(rats)),
                "stations": acc.get("stations", 0),
                "park_walk_pct": acc.get("park_walk_pct"),
                "subway_walk_pct": acc.get("subway_walk_pct"),
                # normalized metrics the map scores on
                "trees_per_km2": round(total(trees) / area, 1) if area else None,
                "dogs_per_1k": per_k(total(dogs)),
                "food_per_km2": round(n_food / area, 1) if area else None,
                "noise_addrs_per_1k": per_k(total(noise_addrs)),
                "rats_per_1k": per_k(total(rats)),
                "park_dist_m": acc.get("park_dist_m"),
                "subway_dist_m": acc.get("subway_dist_m"),
            },
            "geometry": geom,
        })

    out = {
        "type": "FeatureCollection",
        "metadata": {
            "built": today.isoformat(),
            "complaints_window": [start.isoformat(), end.isoformat()],
            "dog_license_extract_year": year,
            "sources": {**{k: f"https://data.cityofnewyork.us/d/{v}" for k, v in DATASETS.items()},
                        "subway": f"https://data.ny.gov/d/{SUBWAY}"},
            "park_rule": {"types": PARK_TYPES, "min_acres": MIN_PARK_ACRES},
        },
        "features": sorted(features, key=lambda f: f["properties"]["zip"]),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        json.dump(out, fh, separators=(",", ":"))
    print(f"Wrote {len(features)} ZIPs → {os.path.relpath(OUT)} ({os.path.getsize(OUT) // 1024} KB)", file=sys.stderr)


if __name__ == "__main__":
    main()
