import csv
import hashlib
import math
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import osmium as o
import shapely as s

city = sys.argv[1]
data = Path(".cache")
pbf = data / (city + ".pbf")
r = o.io.Reader(str(pbf))
stamp = r.header().get("osmosis_replication_timestamp")
print(city, stamp, flush=True)
r.close()
anchors = [p for p in csv.DictReader(open("anchors.csv")) if p["city"] == city]
ll = np.array([(float(p["lon"]), float(p["lat"])) for p in anchors])
origin = ll.mean(axis=0)
scale = np.array([111320 * math.cos(math.radians(origin[1])), 111320])
xy = (ll - origin) * scale
lo, la = ll.min(axis=0) - 2800 / scale
hi, ha = ll.max(axis=0) + 2800 / scale


def inside(loc):
    return lo < loc.lon < hi and la < loc.lat < ha


factory = o.geom.WKBFactory()
areas = defaultdict(list)
points = defaultdict(list)
lines = defaultdict(list)


def assign(t):
    a = t.get("amenity")
    shop = t.get("shop")
    if a in ("restaurant", "fast_food", "food_court"):
        return "food"
    if a in ("cafe", "ice_cream") or shop in ("bakery", "coffee", "pastry"):
        return "cafe"
    if a in ("bar", "pub", "biergarten", "nightclub"):
        return "bars"
    if a in ("theatre", "cinema", "music_venue", "arts_centre", "library") or t.get(
        "tourism"
    ) in ("museum", "gallery"):
        return "culture"
    if shop and shop not in ("no", "vacant", "closed", "yes"):
        return "retail"
    if t.get("railway") in ("station", "halt", "subway_entrance"):
        return "rail"


keys = (
    "amenity",
    "shop",
    "tourism",
    "railway",
    "building",
    "natural",
    "waterway",
    "leisure",
    "landuse",
)
fp = (
    o.FileProcessor(str(pbf))
    .with_locations()
    .with_areas(o.filter.KeyFilter(*keys))
    .with_filter(o.filter.KeyFilter(*keys, "highway"))
)
for ob in fp:
    t = ob.tags
    if ob.is_node():
        if inside(ob.location) and (key := assign(t)):
            points[key].append((ob.location.lon, ob.location.lat, t.get("name", "")))
    elif ob.is_way():
        h = t.get("highway")
        coast = t.get("natural") == "coastline"
        if not coast and (
            h
            not in (
                "motorway",
                "trunk",
                "primary",
                "secondary",
                "tertiary",
                "unclassified",
                "residential",
                "pedestrian",
                "living_street",
                "road",
                "busway",
            )
            or t.get("area") == "yes"
            or t.get("tunnel") == "yes"
        ):
            continue
        if len(ob.nodes) > 1 and (coast or inside(ob.nodes[0].location)):
            lines["coast" if coast else "street"].append(
                bytes.fromhex(factory.create_linestring(ob))
            )
    elif ob.is_area():
        water = t.get("natural") == "water" or t.get("waterway") == "riverbank"
        try:
            if not water and not inside(next(iter(ob.outer_rings()))[0].location):
                continue
            green = (
                t.get("leisure") in ("park", "garden", "recreation_ground")
                or t.get("landuse")
                in ("grass", "forest", "recreation_ground", "village_green", "cemetery")
                or t.get("natural") == "wood"
            )
            building = t.get("building") not in (None, "no", "construction", "roof")
            key = assign(t)
            if not (key or water or green or building):
                continue
            geo = bytes.fromhex(factory.create_multipolygon(ob))
            if water:
                areas["water"].append(geo)
            if green:
                areas["green"].append(geo)
            if building:
                areas["built"].append(geo)
                if t.get("building:levels") or t.get("height"):
                    areas["height"].append(geo)
            if key:
                q = s.point_on_surface(s.from_wkb(geo))
                points[key].append((q.x, q.y, t.get("name", "")))
        except (RuntimeError, StopIteration, IndexError):
            continue


def project(gs):
    return s.transform(s.from_wkb(gs), lambda p: (p - origin) * scale)


shapes = {k: project(v) for k, v in dict(**areas, **lines).items()}
print(city, {k: len(v) for k, v in shapes.items()}, flush=True)
with open(data / (city + ".pkl"), "wb") as out:
    pickle.dump(
        (
            anchors,
            xy,
            origin,
            scale,
            points,
            shapes,
            stamp,
            hashlib.sha256(pbf.read_bytes()).hexdigest(),
        ),
        out,
    )
