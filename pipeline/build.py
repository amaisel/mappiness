#!/usr/bin/env python3
"""Build docs/data/mappiness.geojson from NYC Open Data.

Pulls a handful of "happiness ingredients" per ZIP code (MODZCTA) from the
NYC Open Data Socrata API, aggregates them server-side, and joins them onto
simplified ZIP boundaries. Standard library only, so `python3 pipeline/build.py`
is all it takes.

Raw API responses are cached in pipeline/.cache/; pass --refresh to refetch.
"""

import argparse
import csv
import datetime as dt
import gzip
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
    "trees": "hn5i-inap",  # Forestry Tree Points: Parks' tree inventory, updated every 2 weeks
    "tree_spaces": "82zj-84is",  # Forestry Planting Spaces: says which trees stand on streets
    "neighborhoods": "uvpi-gqnh",  # 2015 Street Tree Census, used only for its neighborhood names
    "dogs": "nu7n-tubp",  # NYC Dog Licensing Dataset
    "food": "43nn-pn8j",  # DOHMH Restaurant Inspection Results
    "311": "erm2-nwe9",  # 311 Service Requests from 2020 to Present
    "parks": "enfh-gkve",  # Parks Properties
    "crime": "5uac-w243",  # NYPD Complaint Data Current (Year To Date)
    "crime_history": "qgea-i56i",  # NYPD Complaint Data Historic
    "housing": "8zyi-kxay",  # DCP Housing Database by 2020 Census Block
}
LODES_YEAR = 2024  # latest year in LODES 8.5
ACS_YEAR = 2024  # last year of the newest 5-year American Community Survey (2020-2024)
NYC_COUNTIES = {"36005", "36047", "36061", "36081", "36085"}  # Bronx, Kings, New York, Queens, Richmond
SUBWAY = "39hk-dx4f"  # MTA Subway Stations (data.ny.gov), includes Staten Island Railway

# Park types people can actually spend an afternoon in. Leaves out parkway
# margins, traffic triangles, malls, strips, lots and other non-destinations.
PARK_TYPES = [
    "Flagship Park", "Community Park", "Neighborhood Park", "Nature Area",
    "Playground", "Jointly Operated Playground", "Recreational Field/Courts",
    "Waterfront Facility", "Historic House Park", "Garden",
]
# Areas whose street trees NYC Parks doesn't manage, so "almost no trees" would be wrong.
TREE_GAPS = {
    "10044": "Roosevelt Island's streets are run by the Roosevelt Island Operating Corporation, not NYC Parks",
    "11697": "Breezy Point's streets are private, inside the Breezy Point Cooperative",
}
# Census ZCTAs that no MODZCTA lists: 11439 is St. John's University, inside the map's 11432.
EXTRA_ZCTAS = {"11432": ["11439"]}
# Names for ZIPs the tree census can't name (it has no trees there).
ZIP_NAMES = {"10044": "Roosevelt Island"}
# Per-resident figures swing widely where few people live.
SMALL_POP = 10_000

# Radii for the "around your home" counts.
TREE_RADIUS_M = 200  # the trees on your own and neighboring blocks
FOOD_RADIUS_M = 800  # restaurants within about a 10-minute walk

# Neighborhood names come from the city's 2010 Neighborhood Tabulation Areas,
# which don't always use the names people search for. Extra search terms:
AKA = {
    "Clinton": ["Hell's Kitchen"],
    "North Side-South Side": ["Williamsburg"],
    "Bedford": ["Bed-Stuy", "Bedford-Stuyvesant"],
    "Stuyvesant Heights": ["Bed-Stuy", "Bedford-Stuyvesant"],
    "Queensbridge-Ravenswood-Long Island City": ["LIC"],
    "Battery Park City-Lower Manhattan": ["Financial District", "FiDi"],
    "Lenox Hill-Roosevelt Island": ["Upper East Side"],
    "Yorkville": ["Upper East Side"],
    "Lincoln Square": ["Upper West Side"],
    "Hamilton Heights": ["West Harlem"],
    "Manhattanville": ["West Harlem"],
    "West Village": ["Greenwich Village"],
    "Lower East Side": ["LES"],
    "Stuyvesant Town-Cooper Village": ["Stuy Town"],
    "Prospect Lefferts Gardens-Wingate": ["PLG"],
    "Mott Haven-Port Morris": ["South Bronx"],
    "Melrose South-Mott Haven North": ["South Bronx"],
    "Morrisania-Melrose": ["South Bronx"],
    "Ft. Totten-Bay Terrace-Clearview": ["Fort Totten"],
    "Grasmere-Arrochar-Ft. Wadsworth": ["Fort Wadsworth"],
    "St. Albans": ["Saint Albans"],
    "West New Brighton-New Brighton-St. George": ["Saint George"],
    "Hammels-Arverne-Edgemere": ["Rockaway"],
    "Breezy Point-Belle Harbor-Rockaway Park-Broad Channel": ["Rockaway"],
}
# Where a neighborhood area is too broad (Hunters Point is grouped with
# Sunnyside), attach the name to specific ZIPs instead.
ZIP_AKA = {
    "11101": ["Long Island City", "LIC"],
    "11109": ["Long Island City", "LIC"],
    "11105": ["Astoria", "Ditmars"],  # the "Steinway" area also reaches into East Elmhurst
}


# Download dates of every file this run used. Cached ones can predate the build.
DOWNLOADED = set()


def soql(dataset, fmt="json", refresh=False, api=NYC_API, **params):
    """Run a SoQL query, caching the response on disk."""
    query = urllib.parse.urlencode({f"${k}": v for k, v in params.items()})
    url = f"{api}/{dataset}.{fmt}?{query}"
    key = f"{dataset}-{abs(hash_str(url)):x}.{fmt}"
    headers = {}
    if os.environ.get("SOCRATA_APP_TOKEN"):
        headers["X-App-Token"] = os.environ["SOCRATA_APP_TOKEN"]
    path = fetch(url, key, refresh, f"{dataset} {params.get('where', '')[:70]}", headers)
    with open(path) as f:
        return json.load(f)


def fetch(url, key, refresh=False, label=None, headers=None):
    """Download url into the cache as `key` (unless already there) and return its path."""
    path = os.path.join(CACHE, key)
    if not refresh and os.path.exists(path):
        DOWNLOADED.add(dt.date.fromtimestamp(os.path.getmtime(path)))
        return path
    headers = {"User-Agent": "mappiness/1.0", **(headers or {})}
    for attempt in range(4):
        try:
            print(f"  GET {label or url}", file=sys.stderr)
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
    DOWNLOADED.add(dt.date.today())
    return path


LODES_BASE = "https://lehd.ces.census.gov/data/lodes/LODES8/ny"


def block_crosswalk(refresh=False):
    """Every 2020 census block in New York State, with its county, ZCTA and internal point."""
    with gzip.open(fetch(f"{LODES_BASE}/ny_xwalk.csv.gz", "lodes-ny_xwalk.csv.gz", refresh), "rt", newline="") as f:
        yield from csv.DictReader(f)


def block_points(refresh=False):
    """2020 census block -> (lon, lat) of its internal point, for NYC blocks."""
    return {r["tabblk2020"]: (float(r["blklondd"]), float(r["blklatdd"]))
            for r in block_crosswalk(refresh) if r["cty"] in NYC_COUNTIES}


def housing_units(refresh=False):
    """2020 census block -> housing units.

    2020 Census units plus net units completed since, from City Planning's
    Housing Database. Tax-lot data (PLUTO) was tried first, but it roughly
    doubles the units at large complexes such as Roosevelt Island and
    Starrett City.
    """
    since = ["comp2021", "comp2022", "comp2023", "comp2024", "cmp2025", "comp2026"]
    rows = soql(DATASETS["housing"], refresh=refresh, select="cenblock2020, cenunits20, " + ", ".join(since), limit=100000)
    units = {r["cenblock2020"]: float(r.get("cenunits20") or 0) + sum(float(r.get(c) or 0) for c in since) for r in rows}
    return {block: n for block, n in units.items() if n > 0}


def home_points(blocks, refresh=False):
    """Housing units as (lon, lat, units) points, one per census block."""
    return [(*blocks[block], n) for block, n in housing_units(refresh).items() if block in blocks]


def zip_features(refresh=False):
    zips = soql(DATASETS["zips"], fmt="geojson", refresh=refresh, limit=500)
    return [f for f in zips["features"] if f["properties"]["modzcta"] != "99999" and f.get("geometry")]


def zip_members(props):
    """USPS ZIP codes inside a MODZCTA: its census ZCTAs plus ZIPs only in its label.

    The ZCTA list dates from 2010, so newer ZIPs such as 11249 (Williamsburg
    waterfront) appear only in the label; without them their 311 calls, dogs,
    trees and restaurants would be dropped.
    """
    zips = props["zcta"].split(",") + props["label"].split(",") + EXTRA_ZCTAS.get(props.get("modzcta"), [])
    return sorted({z.strip() for z in zips if z.strip()})


def park_polygons(refresh=False):
    """MultiPolygon coordinates of every park of a destination type, any size."""
    types = ", ".join(f"'{t}'" for t in PARK_TYPES)
    parks = soql(DATASETS["parks"], fmt="geojson", refresh=refresh, select="gispropnum, typecategory, acres, multipolygon",
                 where=f"typecategory in ({types})", limit=50000)
    return [access.multipolygon(f["geometry"]) for f in parks["features"] if f.get("geometry")]


def station_points(refresh=False):
    rows = soql(SUBWAY, refresh=refresh, api=NYS_API, select="stop_name, gtfs_longitude, gtfs_latitude", limit=5000)
    return [(float(r["gtfs_longitude"]), float(r["gtfs_latitude"])) for r in rows]


def street_trees(trees, spaces):
    """(lon, lat, 1) for each tree whose planting space is on a street, not in a park."""
    on_street = {s["globalid"] for s in spaces}
    return [(*t["location"]["coordinates"], 1) for t in trees
            if t.get("location") and t.get("plantingspaceglobalid") in on_street]


def tree_rows(refresh=False):
    """(living trees, street planting spaces) from Parks' forestry inventory."""
    # "Full" leaves out stumps, shafts and the retired records of removed trees.
    trees = soql(DATASETS["trees"], refresh=refresh, select="plantingspaceglobalid, location",
                 where="tpstructure = 'Full' AND tpcondition != 'Dead'", limit=3_000_000)
    spaces = soql(DATASETS["tree_spaces"], refresh=refresh, select="globalid, zipcode",
                  where="pssite = 'Street'", limit=3_000_000)
    return trees, spaces


def tree_locations(refresh=False):
    return street_trees(*tree_rows(refresh))


def restaurant_locations(refresh=False):
    # One point per restaurant. ~3% lack coordinates, mostly airport terminals and new permits.
    rows = soql(DATASETS["food"], refresh=refresh, select="camis, max(latitude) as lat, max(longitude) as lon",
                where="latitude > 40 AND longitude < -73", group="camis", limit=100000)
    return [(float(r["lon"]), float(r["lat"]), 1) for r in rows]


def lodes_points(year, blocks, refresh=False):
    """Jobs located in NYC census blocks, from the Census Bureau's LODES data.

    Returns {"jobs": [...], "resident_workers": [...]} as (lon, lat, count)
    points: primary jobs by where people work (WAC) and by where the workers
    live (RAC). Primary jobs count each worker once, even with a second job.
    """
    out = {}
    for name, kind, col in (("jobs", "wac", "w_geocode"), ("resident_workers", "rac", "h_geocode")):
        fname = f"ny_{kind}_S000_JT01_{year}.csv.gz"
        with gzip.open(fetch(f"{LODES_BASE}/{kind}/{fname}", f"lodes-{fname}", refresh), "rt", newline="") as f:
            out[name] = [(*blocks[r[col]], int(r["C000"])) for r in csv.DictReader(f) if r[col] in blocks]
    return out


ACS_BASE = "https://www2.census.gov/programs-surveys/acs/summary_file"


def acs_population(lines):
    """Total population by ZCTA and by NYC block group, from an ACS summary file of table B01003."""
    zctas, groups = {}, {}
    for r in csv.DictReader(lines, delimiter="|"):
        level, code = r["GEO_ID"][:3], r["GEO_ID"].partition("US")[2]
        if level == "860":
            zctas[code] = int(r["B01003_E001"])
        elif level == "150" and code[:5] in NYC_COUNTIES:
            groups[code] = int(r["B01003_E001"])
    return zctas, groups


def city_population(zctas, groups, xwalk, units):
    """ZCTA -> residents inside New York City.

    Most ZCTAs lie fully in the city and keep their published figure. A few in
    eastern Queens and the north Bronx reach into the suburbs (11001 has 25,000
    people, about 3,500 of them in the city). For those, each city block group's
    residents are split across its blocks by housing units, and only the city
    blocks in the ZCTA count.

    xwalk: (block, county, ZCTA) rows; units: block -> housing units.
    """
    outside, group_units, share = set(), {}, {}
    for block, county, zcta in xwalk:
        if county not in NYC_COUNTIES:
            outside.add(zcta)
            continue
        n = units.get(block, 0)
        group_units[block[:12]] = group_units.get(block[:12], 0) + n
        key = (zcta, block[:12])
        share[key] = share.get(key, 0) + n
    out, partial = {z: zctas.get(z, 0) for z, _ in share if z not in outside}, {}
    for (zcta, group), n in share.items():
        if zcta in outside and n:
            partial[zcta] = partial.get(zcta, 0) + groups.get(group, 0) * n / group_units[group]
    return {**out, **{z: round(n) for z, n in partial.items()}}


def population(units, refresh=False):
    name = f"acsdt5y{ACS_YEAR}-b01003.dat"
    with open(fetch(f"{ACS_BASE}/{ACS_YEAR}/table-based-SF/data/5YRData/{name}", name, refresh), newline="") as f:
        zctas, groups = acs_population(f)
    xwalk = [(r["tabblk2020"], r["cty"], r["zcta"]) for r in block_crosswalk(refresh)]
    return city_population(zctas, groups, xwalk, units)


def hash_str(s):
    # Stable across runs, unlike hash().
    h = 1469598103934665603
    for ch in s.encode():
        h = ((h ^ ch) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def borough(zip_code):
    z = int(zip_code)
    if 10000 <= z < 10300:
        return "Manhattan"
    if 10300 <= z < 10400:
        return "Staten Island"
    if 10400 <= z < 10500:
        return "Bronx"
    if 11200 <= z < 11300:
        return "Brooklyn"
    return "Queens"  # 110xx, 111xx, 113xx, 114xx, 116xx


def crime_points(start, end, refresh=False):
    """Felony and misdemeanor complaints in [start, end), grouped by location.

    The NYPD splits complaints into a year-to-date dataset and a historic one,
    so a trailing 12-month window usually needs both.
    """
    points = {"felonies": [], "misdemeanors": []}
    key = {"FELONY": "felonies", "MISDEMEANOR": "misdemeanors"}
    for dataset in (DATASETS["crime_history"], DATASETS["crime"]):
        rows = soql(dataset, refresh=refresh, select="latitude, longitude, law_cat_cd, count(*) as n",
                    where=(f"rpt_dt >= '{start}' AND rpt_dt < '{end}' AND latitude IS NOT NULL "
                           "AND law_cat_cd in ('FELONY', 'MISDEMEANOR')"),
                    group="latitude, longitude, law_cat_cd", limit=1_000_000)
        for r in rows:
            points[key[r["law_cat_cd"]]].append((float(r["longitude"]), float(r["latitude"]), int(r["n"])))
    return points


def grouped(dataset, zip_field, select, where=None, refresh=False):
    params = {"select": f"{zip_field} as zip, {select} as n", "group": zip_field, "limit": 50000}
    if where:
        params["where"] = where
    return {r["zip"]: float(r["n"]) for r in soql(dataset, refresh=refresh, **params) if r.get("zip")}


def active_dogs(refresh=False):
    """(licenses per ZIP, extract year, as-of date) for the newest dog extract.

    An extract is a snapshot that stops at its last issue date, so "active" has
    to mean active on that day. Checking expiry against today's date instead
    drops every license whose renewal the extract is too old to hold.
    """
    newest = soql(DATASETS["dogs"], refresh=refresh, select="extract_year, max(licenseissueddate) as d",
                  group="extract_year", order="extract_year DESC", limit=1)[0]
    year, as_of = newest["extract_year"], newest["d"][:10]
    counts = grouped(DATASETS["dogs"], "zipcode", "count(*)",
                     f"extract_year = '{year}' AND licenseexpireddate >= '{as_of}'", refresh)
    return counts, year, as_of


def distinct_addresses(rows):
    """ZIP -> number of different addresses, given 311 rows of zip and address.

    311 pads some street names ("69 WEST   68 STREET" and "69 WEST 68 STREET"
    are the same building), so runs of spaces are collapsed before counting.
    """
    seen = {}
    for r in rows:
        address = " ".join((r.get("address") or "").split())
        if r.get("zip") and address:
            seen.setdefault(r["zip"], set()).add(address)
    return {z: len(a) for z, a in seen.items()}


def complaint_addresses(where, refresh=False):
    return distinct_addresses(soql(DATASETS["311"], refresh=refresh, where=where, limit=1_000_000,
                                   select="incident_zip as zip, incident_address as address",
                                   group="incident_zip, incident_address"))


def complaint_filters(start, end):
    """SoQL filters for noise and rodent complaints created in [start, end)."""
    window = f"created_date >= '{start}' AND created_date < '{end}'"
    return f"{window} AND starts_with(complaint_type, 'Noise')", f"{window} AND complaint_type = 'Rodent'"


def per_1k(n, pop):
    return round(1000 * n / pop, 2) if pop >= 500 else None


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
    noise_where, rat_where = complaint_filters(start, end)

    print("Fetching ZIP boundaries…", file=sys.stderr)
    zips = soql(DATASETS["zips"], fmt="geojson", refresh=rf, limit=500)

    print(f"Fetching {ACS_YEAR - 4}-{ACS_YEAR} population…", file=sys.stderr)
    people = population(housing_units(rf), rf)

    print("Fetching neighborhood names…", file=sys.stderr)
    # The 2015 tree census tags every tree with its neighborhood, so the one holding
    # the most trees in a ZIP makes a good human-readable name for it.
    hoods = {}
    for r in soql(DATASETS["neighborhoods"], refresh=rf, select="zipcode, nta_name, count(*) as n",
                  group="zipcode, nta_name", limit=50000):
        if r.get("zipcode") and r.get("nta_name"):
            hoods.setdefault(r["zipcode"], {})[r["nta_name"]] = float(r["n"])

    print("Fetching dog licenses…", file=sys.stderr)
    dogs, year, dogs_as_of = active_dogs(rf)

    print("Fetching restaurants…", file=sys.stderr)
    food = grouped(DATASETS["food"], "zipcode", "count(distinct camis)", None, rf)
    grade_a = grouped(DATASETS["food"], "zipcode", "count(distinct camis)", "grade = 'A'", rf)

    print(f"Fetching 311 complaints {start} → {end} (slow)…", file=sys.stderr)
    noise_calls = grouped(DATASETS["311"], "incident_zip", "count(*)", noise_where, rf)
    noise_addrs = complaint_addresses(noise_where, rf)
    rats = grouped(DATASETS["311"], "incident_zip", "count(*)", rat_where, rf)
    # Like noise, count addresses rather than calls: one Astoria building logged 447 rodent calls.
    rat_addrs = complaint_addresses(rat_where, rf)

    print("Fetching parks and subway stations…", file=sys.stderr)
    parks = park_polygons(rf)
    stations = station_points(rf)

    print("Fetching NYPD complaints…", file=sys.stderr)
    # The current-year dataset is published quarterly; end the window at its last report date.
    last = soql(DATASETS["crime"], refresh=rf, select="max(rpt_dt) as d")[0]["d"][:10]
    crime_end = dt.date.fromisoformat(last) + dt.timedelta(days=1)
    crime_start = crime_end.replace(year=crime_end.year - 1)
    crimes = crime_points(crime_start, crime_end, rf)

    print(f"Fetching Census LODES {LODES_YEAR} jobs for daytime population…", file=sys.stderr)
    blocks = block_points(rf)
    jobs = lodes_points(LODES_YEAR, blocks, rf)

    print("Fetching homes (2020 Census housing units + completions since)…", file=sys.stderr)
    homes = home_points(blocks, rf)

    print("Fetching street tree and restaurant locations…", file=sys.stderr)
    tree_points = tree_locations(rf)
    food_points = restaurant_locations(rf)

    print("Measuring park and subway access on a 50 m grid…", file=sys.stderr)
    real_zips = zip_features(rf)
    reach = access.zip_access(
        real_zips,
        parks,
        stations,
        homes=homes,
        tallies={**crimes, **jobs, "trees_in_zip": tree_points, "restaurants_in_zip": food_points},
        nearby={"trees_near_home": (tree_points, TREE_RADIUS_M), "food_near_home": (food_points, FOOD_RADIUS_M)},
    )

    features = []
    for f in zips["features"]:
        p = f["properties"]
        if p["modzcta"] == "99999" or not f.get("geometry"):
            continue
        members = zip_members(p)
        total = lambda d: sum(d.get(z, 0) for z in members)  # noqa: E731
        pop = total(people)
        geom, area = shrink_geometry(f["geometry"])
        n_food = total(food)
        acc = reach.get(p["modzcta"], {})
        # Daytime population: residents, minus residents who leave for work, plus
        # everyone whose job is here (the Census "commuter-adjusted" population).
        day_pop = pop - acc.get("resident_workers", 0) + acc.get("jobs", 0)
        felonies = acc.get("felonies", 0)
        votes = {}
        for z in members:
            for hood, n in hoods.get(z, {}).items():
                votes[hood] = votes.get(hood, 0) + n
        features.append({
            "type": "Feature",
            "properties": {
                "zip": p["modzcta"],
                "label": p["label"],
                "name": ZIP_NAMES.get(p["modzcta"]) or (max(votes, key=votes.get) if votes else None),
                # every neighborhood holding at least 10% of the ZIP's trees, for search
                "hoods": sorted((h for h, n in votes.items() if n >= 0.1 * sum(votes.values())),
                                key=lambda h: -votes[h]),
                "borough": borough(p["modzcta"]),
                "aka": sorted({a for h in votes for a in AKA.get(h, [])} | set(ZIP_AKA.get(p["modzcta"], []))),
                "pop": pop,
                "area_km2": round(area, 2),
                # raw counts
                "trees": acc.get("trees_in_zip", 0),
                "dogs": int(total(dogs)),
                "restaurants": int(n_food),
                "grade_a": int(total(grade_a)),
                "noise_calls": int(total(noise_calls)),
                "noise_addresses": int(total(noise_addrs)),
                "rat_calls": int(total(rats)),
                "rat_addresses": int(total(rat_addrs)),
                "stations": acc.get("stations", 0),
                "homes": acc.get("homes", 0),
                "park_walk_pct": acc.get("park_walk_pct"),
                "subway_walk_pct": acc.get("subway_walk_pct"),
                "felonies": acc.get("felonies", 0),
                "misdemeanors": acc.get("misdemeanors", 0),
                "jobs": acc.get("jobs", 0),
                "day_pop": day_pop,
                # normalized metrics the map scores on
                "trees_near_home": None if p["modzcta"] in TREE_GAPS else acc.get("trees_near_home"),
                "small_pop": pop < SMALL_POP,
                "dogs_per_1k": per_1k(total(dogs), pop),
                "food_near_home": acc.get("food_near_home"),
                "noise_addrs_per_1k": per_1k(total(noise_addrs), pop),
                "rats_per_1k": per_1k(total(rat_addrs), pop),
                "park_dist_m": acc.get("park_dist_m"),
                "park_acres_near": acc.get("park_acres_near"),
                "subway_dist_m": acc.get("subway_dist_m"),
                "felonies_per_1k": per_1k(felonies, pop),
                "felonies_per_1k_day": round(1000 * felonies / day_pop, 2) if day_pop >= 500 else None,
                "felonies_per_km2": round(felonies / area, 1) if area else None,
            },
            "geometry": geom,
        })

    out = {
        "type": "FeatureCollection",
        "metadata": {
            "built": today.isoformat(),
            "oldest_download": min(DOWNLOADED).isoformat(),
            "complaints_window": [start.isoformat(), end.isoformat()],
            "crime_window": [crime_start.isoformat(), crime_end.isoformat()],
            "population_years": [ACS_YEAR - 4, ACS_YEAR],
            "lodes_year": LODES_YEAR,
            "dog_license_extract_year": year,
            "dog_license_as_of": dogs_as_of,
            "sources": {**{k: f"https://data.cityofnewyork.us/d/{v}" for k, v in DATASETS.items()},
                        "subway": f"https://data.ny.gov/d/{SUBWAY}"},
            "park_rule": {"types": PARK_TYPES, "min_acres": 0},
            "tree_gaps": TREE_GAPS,
            "radii_m": {"trees": TREE_RADIUS_M, "restaurants": FOOD_RADIUS_M, "park_acres": 800},
        },
        "features": sorted(features, key=lambda f: f["properties"]["zip"]),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        json.dump(out, fh, separators=(",", ":"))
    if min(DOWNLOADED) < today:
        print(f"Some responses came from the cache, the oldest from {min(DOWNLOADED)}; --refresh refetches them.", file=sys.stderr)
    print(f"Wrote {len(features)} ZIPs → {os.path.relpath(OUT)} ({os.path.getsize(OUT) // 1024} KB)", file=sys.stderr)


if __name__ == "__main__":
    main()
