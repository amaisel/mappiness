#!/usr/bin/env python3
"""Check the inputs and the grid math behind docs/data/mappiness.geojson.

Run after `python3 pipeline/build.py` (it reuses the build's cache):

    python3 pipeline/validate.py

1. Totals: every source's points reconcile with a count from the API.
2. Placement: ZIPs assigned from coordinates agree with the address ZIPs the
   datasets carry, and housing units agree with a second source (PLUTO).
3. Grid math: for a random sample of homes, the 50 m grid's distances and
   nearby counts are compared with exact calculations from the raw points
   and polygons.
"""

import bisect
import collections
import json
import math
import os
import random
import sys
from array import array

import access
import build

OUT = build.OUT
random.seed(7)
M_X, M_Y = access.M_PER_DEG_X, access.M_PER_DEG_Y


def meters(a, b):
    return math.hypot((a[0] - b[0]) * M_X, (a[1] - b[1]) * M_Y)


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def corr(a, b):
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return num / math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))


def report(name, ok, detail):
    print(f"  [{'ok' if ok else '!!'}] {name}: {detail}")
    return ok


def main():
    zips = build.zip_features()
    ids = [f["properties"]["modzcta"] for f in zips]
    members = {f["properties"]["modzcta"]: build.zip_members(f["properties"]) for f in zips}
    out = {f["properties"]["zip"]: f["properties"] for f in json.load(open(OUT))["features"]}

    grid = access.Grid(access.bbox_of(zips))
    zone = array("h", [-1]) * grid.n
    for k, f in enumerate(zips):
        grid.burn(zone, access.multipolygon(f["geometry"]), k)

    def place(points):
        tally = dict.fromkeys(ids, 0.0)
        for lon, lat, w in points:
            k = access.nearest_zone(grid, zone, lon, lat)
            if k is not None:
                tally[ids[k]] += w
        return tally

    def by_modzcta(address_counts):
        return {z: sum(address_counts.get(m, 0) for m in members[z]) for z in ids}

    blocks = build.block_points()
    homes = build.home_points(blocks)
    tree_rows, spaces = build.tree_rows()
    trees = build.street_trees(tree_rows, spaces)
    # 11101, or 11101.0: the ZIP column is numeric. Spaces without one can't be checked.
    space_zip = {s["globalid"]: str(s["zipcode"])[:5] for s in spaces if s.get("zipcode")}
    tree_zips = collections.Counter(space_zip[t["plantingspaceglobalid"]] for t in tree_rows
                                    if t.get("plantingspaceglobalid") in space_zip)
    food = build.restaurant_locations()
    parks = build.park_polygons()
    stations = build.station_points()
    passed = True

    print("1. Totals against the source APIs")
    unmatched = len({t.get("plantingspaceglobalid") for t in tree_rows} - {s["globalid"] for s in build.soql(
        build.DATASETS["tree_spaces"], select="globalid", limit=3_000_000)})
    passed &= report("street trees", unmatched / len(trees) < 0.005,
                     f"{len(trees):,} on streets of {len(tree_rows):,} living trees; {unmatched:,} planting spaces not found")
    n_food = int(build.soql(build.DATASETS["food"], select="count(distinct camis) as n")[0]["n"])
    passed &= report("restaurants", len(food) / n_food > 0.95,
                     f"{len(food):,} located of {n_food:,} ({100 * (1 - len(food) / n_food):.1f}% have no coordinates)")
    units = sum(u for *_, u in homes)
    passed &= report("homes", 3.5e6 < units < 4.1e6, f"{units:,.0f} housing units (2020 Census 3,618,633 + completions since)")
    placed = sum(p["homes"] for p in out.values())
    passed &= report("homes placed in ZIPs", abs(placed - units) / units < 0.001, f"{placed:,} of {units:,.0f}")

    zctas, groups = build.acs_population(open(os.path.join(build.CACHE, f"acsdt5y{build.ACS_YEAR}-b01003.dat"), newline=""))
    people, city = sum(p["pop"] for p in out.values()), sum(groups.values())
    passed &= report("population", abs(people / city - 1) < 0.002, f"{people:,} residents of {city:,} in the city's block groups")

    print("2. Placement: coordinates vs addresses, and a second housing source")
    for name, points, address in (
        ("street trees", trees, tree_zips),
        ("restaurants", food, build.grouped(build.DATASETS["food"], "zipcode", "count(distinct camis)",
                                            "latitude > 40 AND longitude < -73")),
    ):
        by_loc, by_addr = place(points), by_modzcta(address)
        big = [z for z in ids if by_addr[z] >= 50]
        close = sum(1 for z in big if abs(by_loc[z] - by_addr[z]) <= 0.15 * by_addr[z])
        r = corr([by_loc[z] for z in ids], [by_addr[z] for z in ids])
        worst = sorted(big, key=lambda z: -abs(by_loc[z] / by_addr[z] - 1))[:3]
        passed &= report(name, r > 0.95, f"r = {r:.3f}; {close}/{len(big)} ZIPs within 15% of the address count; "
                         "largest gaps " + ", ".join(f"{z} {by_loc[z]:.0f} vs {by_addr[z]:.0f}" for z in worst))
    pluto = place([(float(r["lon"]), float(r["lat"]), float(r["units"])) for r in build.soql(
        "64uk-42ks", select="borough, block, sum(latitude * unitsres) / sum(unitsres) as lat, "
                            "sum(longitude * unitsres) / sum(unitsres) as lon, sum(unitsres) as units",
        where="unitsres > 0 AND latitude IS NOT NULL", group="borough, block, zipcode", limit=100000)])
    r = corr([pluto[z] for z in ids], [out[z]["homes"] for z in ids])
    close = sum(1 for z in ids if abs(pluto[z] - out[z]["homes"]) <= 0.15 * out[z]["homes"])
    worst = sorted(ids, key=lambda z: -abs(pluto[z] / out[z]["homes"] - 1))[:3]
    passed &= report("homes vs PLUTO tax lots", r > 0.95, f"r = {r:.3f}; {close}/{len(ids)} ZIPs within 15%; largest gaps "
                     + ", ".join(f"{z} PLUTO {pluto[z]:,.0f} vs {out[z]['homes']:,}" for z in worst))

    print("3. Grid math vs exact calculations (300 random homes)")
    sample = random.sample([h for h in homes if grid.cell(h[0], h[1])], 300)

    def center(lon, lat):
        r, c = grid.cell(lon, lat)
        return (grid.west + (c + 0.5) * grid.dx, grid.north - (r + 0.5) * grid.dy), r * grid.w + c

    # nearby counts: exact count of raw points within the radius of the cell center
    for name, points, radius in (("trees within 200 m", trees, build.TREE_RADIUS_M),
                                 ("restaurants within 800 m", food, build.FOOD_RADIUS_M)):
        buckets = {}
        for p in points:
            rc = grid.cell(p[0], p[1])
            if rc:
                buckets.setdefault(rc, []).append(p)
        cells = {center(lon, lat)[1] for lon, lat, _ in sample}
        fast = access.disk_counts(grid, points, radius, cells)
        reach = int(radius / grid.cell_m) + 2
        errs = []
        for lon, lat, _ in sample:
            (cx, cy), i = center(lon, lat)
            r0, c0 = divmod(i, grid.w)
            exact = sum(1 for dr in range(-reach, reach + 1) for dc in range(-reach, reach + 1)
                        for p in buckets.get((r0 + dr, c0 + dc), ()) if meters(p, (cx, cy)) <= radius)
            errs.append(abs(fast[i] - exact) / max(exact, 10))
        passed &= report(name, pct(errs, 0.5) < 0.1,
                         f"median error {100 * pct(errs, 0.5):.1f}%, 90th percentile {100 * pct(errs, 0.9):.1f}%")

    # distances: exact distance from the cell center to the nearest park edge or station
    # distances: the pipeline's grid result for each home vs an exact search over raw geometry
    park_mask = bytearray(grid.n)
    for coords in parks:
        grid.burn(park_mask, coords, 1)
    park_x, park_y, _ = grid.nearest(access.edge_points(parks), inside=park_mask)
    stop_x, stop_y, _ = grid.nearest(stations)
    rings = [(ring, (min(x for x, _ in ring), min(y for _, y in ring), max(x for x, _ in ring), max(y for _, y in ring)))
             for coords in parks for poly in coords for ring in poly]

    def seg_dist(p, a, b):
        ax, ay, bx, by = (a[0] - p[0]) * M_X, (a[1] - p[1]) * M_Y, (b[0] - p[0]) * M_X, (b[1] - p[1]) * M_Y
        dx, dy = bx - ax, by - ay
        t = 0 if dx == dy == 0 else max(0, min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
        return math.hypot(ax + t * dx, ay + t * dy)

    def exact_park(p, bound):
        best, inside = bound, False
        pad_x, pad_y = bound / M_X, bound / M_Y
        for ring, (x0, y0, x1, y1) in rings:
            if p[0] < x0 - pad_x or p[0] > x1 + pad_x or p[1] < y0 - pad_y or p[1] > y1 + pad_y:
                continue
            for a, b in zip(ring, ring[1:]):
                best = min(best, seg_dist(p, a, b))
                if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                    inside = not inside
        return 0.0 if inside else best

    park_err, stop_err = [], []
    for lon, lat, _ in sample:
        _, i = center(lon, lat)
        x, y = grid.xy(lon, lat)
        grid_park = 0.0 if park_mask[i] else math.hypot(x - park_x[i], y - park_y[i])
        grid_stop = math.hypot(x - stop_x[i], y - stop_y[i])
        park_err.append(abs(grid_park - exact_park((lon, lat), grid_park + 200)))
        stop_err.append(abs(grid_stop - min(meters((lon, lat), s) for s in stations)))
    passed &= report("distance to nearest park", pct(park_err, 0.9) < 25,
                     f"median error {pct(park_err, 0.5):.0f} m, 90th percentile {pct(park_err, 0.9):.0f} m")
    passed &= report("distance to nearest station", pct(stop_err, 0.9) < 25,
                     f"median error {pct(stop_err, 0.5):.0f} m, 90th percentile {pct(stop_err, 0.9):.0f} m")

    # park acres within 800 m: the pipeline's 50 m cells vs a 10 m re-rasterization around each home
    types = ", ".join(f"'{t}'" for t in build.PARK_TYPES)
    listed = float(build.soql(build.DATASETS["parks"], select="sum(acres) as a", where=f"typecategory in ({types})")[0]["a"])
    park_cells = access.area_points(grid, parks)
    rastered = sum(a for *_, a in park_cells)
    passed &= report("park area on the grid", abs(rastered / listed - 1) < 0.05,
                     f"{rastered:,.0f} acres rasterized vs {listed:,.0f} listed ({100 * (rastered / listed - 1):+.1f}%)")
    radius = 800
    few = sample[:40]
    fast = access.disk_counts(grid, park_cells, radius, {center(lon, lat)[1] for lon, lat, _ in few})
    boxes = [(coords, (min(x for poly in coords for x, _ in poly[0]), min(y for poly in coords for _, y in poly[0]),
                       max(x for poly in coords for x, _ in poly[0]), max(y for poly in coords for _, y in poly[0])))
             for coords in parks]
    errs = []
    for lon, lat, _ in few:
        (cx, cy), i = center(lon, lat)
        dx, dy = (radius + 20) / M_X, (radius + 20) / M_Y
        fine = access.Grid((cx - dx, cy - dy, cx + dx, cy + dy), cell_m=10)
        mask = bytearray(fine.n)
        for coords, (x0, y0, x1, y1) in boxes:
            if x1 >= cx - dx and x0 <= cx + dx and y1 >= cy - dy and y0 <= cy + dy:
                fine.burn(mask, coords, 1)
        hx, hy = fine.xy(cx, cy)
        exact = sum(1 for j in range(fine.n) if mask[j] and
                    math.hypot((j % fine.w + 0.5) * 10 - hx, (j // fine.w + 0.5) * 10 - hy) <= radius) * 100 / access.ACRE_M2
        errs.append((abs(fast[i] - exact), abs(fast[i] - exact) / max(exact, 1)))
    passed &= report("park acres within 800 m", pct([e for e, _ in errs], 0.9) < 2,
                     f"median error {pct([e for e, _ in errs], 0.5):.2f} acres ({100 * pct([r for _, r in errs], 0.5):.1f}%), "
                     f"90th percentile {pct([e for e, _ in errs], 0.9):.2f} acres ({100 * pct([r for _, r in errs], 0.9):.1f}%) "
                     "vs a 10 m grid, 40 homes")

    print("\nAll checks passed." if passed else "\nSome checks need a look (marked !!).")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
