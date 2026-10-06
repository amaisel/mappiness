"""Grid-based "how far is it?" measurements, standard library only.

The city is rasterized onto a ~50 m grid. ZIP polygons and park polygons are
burned in with a scanline fill, then a two-pass chamfer distance transform
gives every cell its straight-line distance to the nearest park or station.
Averaging those distances over a ZIP's cells answers "how far is a typical
spot in this ZIP from a park / the subway?" without any GIS dependencies.
"""

import math
import sys
from array import array

CELL_M = 50.0
LAT0 = 40.7  # NYC's latitude, for the local equirectangular projection
M_PER_DEG_Y = 110_570.0
M_PER_DEG_X = 111_320.0 * math.cos(math.radians(LAT0))
INF = 1e9


class Grid:
    def __init__(self, bbox, cell_m=CELL_M):
        west, south, east, north = bbox
        self.west, self.north = west, north
        self.dx = cell_m / M_PER_DEG_X  # cell width in degrees of longitude
        self.dy = cell_m / M_PER_DEG_Y  # cell height in degrees of latitude
        self.cell_m = cell_m
        self.w = int(math.ceil((east - west) / self.dx)) + 1
        self.h = int(math.ceil((north - south) / self.dy)) + 1
        self.n = self.w * self.h

    def cell(self, lon, lat):
        c, r = int((lon - self.west) / self.dx), int((self.north - lat) / self.dy)
        return (r, c) if 0 <= r < self.h and 0 <= c < self.w else None

    def burn(self, out, polygons, value):
        """Set out[i] = value for every cell whose center falls inside the polygons.

        `polygons` is GeoJSON MultiPolygon coordinates. Each polygon's rings are
        filled together with the even-odd rule, so holes stay empty.
        """
        for rings in polygons:
            rows = {}
            for ring in rings:
                for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                    if y1 == y2:
                        continue
                    # rows whose center latitude lies in [min(y), max(y))
                    lo, hi = (y1, y2) if y1 < y2 else (y2, y1)
                    r_top = max(0, math.ceil((self.north - hi) / self.dy - 0.5))
                    r_bot = min(self.h - 1, math.floor((self.north - lo) / self.dy - 0.5))
                    for r in range(r_top, r_bot + 1):
                        yc = self.north - (r + 0.5) * self.dy
                        if lo <= yc < hi:
                            rows.setdefault(r, []).append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            for r, xs in rows.items():
                xs.sort()
                base = r * self.w
                for a, b in zip(xs[0::2], xs[1::2]):
                    c0 = max(0, math.ceil((a - self.west) / self.dx - 0.5))
                    c1 = min(self.w - 1, math.floor((b - self.west) / self.dx - 0.5))
                    for c in range(c0, c1 + 1):
                        out[base + c] = value

    def distance(self, sources):
        """Chamfer distance (meters) from every cell to the nearest source cell.

        Uses 3-4 chamfer weights, which stay within ~8% of true Euclidean distance.
        """
        w, h = self.w, self.h
        d = array("f", (0.0 if s else INF for s in sources))
        a, b = 1.0, math.sqrt(2)
        for r in range(h):
            base = r * w
            for c in range(w):
                i = base + c
                v = d[i]
                if v == 0.0:
                    continue
                if c > 0 and d[i - 1] + a < v:
                    v = d[i - 1] + a
                if r > 0:
                    j = i - w
                    if d[j] + a < v:
                        v = d[j] + a
                    if c > 0 and d[j - 1] + b < v:
                        v = d[j - 1] + b
                    if c < w - 1 and d[j + 1] + b < v:
                        v = d[j + 1] + b
                d[i] = v
        for r in range(h - 1, -1, -1):
            base = r * w
            for c in range(w - 1, -1, -1):
                i = base + c
                v = d[i]
                if v == 0.0:
                    continue
                if c < w - 1 and d[i + 1] + a < v:
                    v = d[i + 1] + a
                if r < h - 1:
                    j = i + w
                    if d[j] + a < v:
                        v = d[j] + a
                    if c > 0 and d[j - 1] + b < v:
                        v = d[j - 1] + b
                    if c < w - 1 and d[j + 1] + b < v:
                        v = d[j + 1] + b
                d[i] = v
        return array("f", (v * self.cell_m for v in d))


def bbox_of(features):
    xs, ys = [], []
    for f in features:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            for x, y in poly[0]:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


def nearest_zone(grid, zone, lon, lat, reach=4):
    """The ZIP a point falls in, or the closest one within `reach` cells.

    Geocoded points often sit on street centerlines, which is exactly where
    ZIP boundaries run, so a point can land in a sliver between polygons.
    """
    rc = grid.cell(lon, lat)
    if not rc:
        return None
    r0, c0 = rc
    k = zone[r0 * grid.w + c0]
    if k >= 0:
        return k
    best, best_d = None, None
    for r in range(max(0, r0 - reach), min(grid.h, r0 + reach + 1)):
        for c in range(max(0, c0 - reach), min(grid.w, c0 + reach + 1)):
            k = zone[r * grid.w + c]
            d = (r - r0) ** 2 + (c - c0) ** 2
            if k >= 0 and d <= reach * reach and (best_d is None or d < best_d):
                best, best_d = k, d
    return best


def multipolygon(geom):
    return geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]


def zip_access(zip_features, parks, stations, homes=None, tallies=None, park_walk_m=400, transit_walk_m=800):
    """Per-ZIP park and subway access, plus point tallies.

    zip_features: GeoJSON features with a "modzcta" property.
    parks: list of MultiPolygon coordinate arrays.
    stations: list of (lon, lat).
    homes: optional (lon, lat, units) points saying where people live. When
        given, distances are averaged over homes, so a ZIP's power plant or
        rail yard doesn't count as much as its apartment blocks.
    tallies: optional {name: iterable of (lon, lat, weight)}; each ZIP gets the
        summed weight of the points that fall inside it under that name.

    Without homes, distances are averaged over each ZIP's non-park cells, so a
    ZIP isn't rewarded for being a park.
    """
    grid = Grid(bbox_of(zip_features))
    zip_ids = [f["properties"]["modzcta"] for f in zip_features]
    zone = array("h", [-1]) * grid.n
    for k, f in enumerate(zip_features):
        grid.burn(zone, multipolygon(f["geometry"]), k)

    park = bytearray(grid.n)
    for coords in parks:
        grid.burn(park, coords, 1)

    stop = bytearray(grid.n)
    n_stations = {}
    for lon, lat in stations:
        rc = grid.cell(lon, lat)
        if rc:
            i = rc[0] * grid.w + rc[1]
            stop[i] = 1
            if zone[i] >= 0:
                n_stations[zone[i]] = n_stations.get(zone[i], 0) + 1

    counts = {}
    for name, points in (tallies or {}).items():
        counts[name] = tally = [0] * len(zip_ids)
        dropped = 0
        for lon, lat, weight in points:
            k = nearest_zone(grid, zone, lon, lat)
            if k is None:
                dropped += weight
            else:
                tally[k] += weight
        if dropped:
            print(f"    {name}: {dropped:,} outside every ZIP (parks, water, airports)", file=sys.stderr)

    home = {}
    for lon, lat, units in homes or ():
        rc = grid.cell(lon, lat)
        if rc:
            i = rc[0] * grid.w + rc[1]
            home[i] = home.get(i, 0) + units

    to_park = grid.distance(park)
    to_stop = grid.distance(stop)

    n = len(zip_ids)
    cells, sum_park, sum_stop = [0] * n, [0.0] * n, [0.0] * n
    near_park, near_stop = [0] * n, [0] * n
    for i in range(grid.n):
        k = zone[i]
        if k < 0:
            continue
        if park[i]:
            continue
        cells[k] += 1
        sum_park[k] += to_park[i]
        sum_stop[k] += to_stop[i]
        near_park[k] += to_park[i] <= park_walk_m
        near_stop[k] += to_stop[i] <= transit_walk_m

    # The same sums again, weighted by homes. A home geocoded into a park or a
    # gap between ZIPs is assigned to the nearest ZIP like any other point.
    units, w_park, w_stop, w_near_park, w_near_stop = [0] * n, [0.0] * n, [0.0] * n, [0] * n, [0] * n
    for i, u in home.items():
        r, c = divmod(i, grid.w)
        k = nearest_zone(grid, zone, grid.west + (c + 0.5) * grid.dx, grid.north - (r + 0.5) * grid.dy)
        if k is None:
            continue
        units[k] += u
        w_park[k] += u * to_park[i]
        w_stop[k] += u * to_stop[i]
        w_near_park[k] += u * (to_park[i] <= park_walk_m)
        w_near_stop[k] += u * (to_stop[i] <= transit_walk_m)

    out = {}
    for k, z in enumerate(zip_ids):
        if units[k]:
            sp, ss, np_, ns, wt = w_park[k], w_stop[k], w_near_park[k], w_near_stop[k], units[k]
        elif cells[k]:
            sp, ss, np_, ns, wt = sum_park[k], sum_stop[k], near_park[k], near_stop[k], cells[k]
        else:
            continue
        out[z] = {
            "homes": units[k],
            "park_dist_m": round(sp / wt),
            "park_walk_pct": round(100 * np_ / wt, 1),
            "subway_dist_m": round(ss / wt),
            "subway_walk_pct": round(100 * ns / wt, 1),
            "stations": n_stations.get(k, 0),
            **{name: tally[k] for name, tally in counts.items()},
        }
    return out
