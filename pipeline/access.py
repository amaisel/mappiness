"""Grid-based "how far is it?" measurements, standard library only.

The city is rasterized onto a ~50 m grid. ZIP polygons and park polygons are
burned in with a scanline fill. A vector-propagation distance transform gives
every cell the location of its nearest park edge or station, so each home's
straight-line distance can be measured exactly from its own location.
Averaging over a ZIP's homes answers "how far is a typical home in this ZIP
from a park / the subway?" without any GIS dependencies.
"""

import math
import sys
from array import array

CELL_M = 50.0
ACRE_M2 = 4046.86
LAT0 = 40.7  # NYC's latitude, for the local equirectangular projection
M_PER_DEG_Y = 110_570.0
M_PER_DEG_X = 111_320.0 * math.cos(math.radians(LAT0))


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

    def xy(self, lon, lat):
        """Local coordinates in meters from the grid's northwest corner."""
        return (lon - self.west) * M_PER_DEG_X, (self.north - lat) * M_PER_DEG_Y

    def nearest(self, seeds, inside=None):
        """For every cell, the (x, y) in meters of the seed nearest its center.

        seeds: (lon, lat) points. inside: optional mask of cells that count as
        distance zero (the inside of a park). Each cell's nearest seed is passed
        to its neighbors in two sweeps over the grid (vector propagation, as in
        Danielsson's distance transform). Distances computed from the result
        are true Euclidean distances to real seed locations, not cell centers.
        """
        w, h, cm = self.w, self.h, self.cell_m
        sx = array("d", [0.0]) * self.n
        sy = array("d", [0.0]) * self.n
        d2 = array("d", [math.inf]) * self.n
        for lon, lat in seeds:
            rc = self.cell(lon, lat)
            if not rc:
                continue
            i = rc[0] * w + rc[1]
            x, y = self.xy(lon, lat)
            dd = (x - (rc[1] + 0.5) * cm) ** 2 + (y - (rc[0] + 0.5) * cm) ** 2
            if dd < d2[i]:
                sx[i], sy[i], d2[i] = x, y, dd
        if inside is not None:
            for i in range(self.n):
                if inside[i]:
                    r, c = divmod(i, w)
                    sx[i], sy[i], d2[i] = (c + 0.5) * cm, (r + 0.5) * cm, 0.0

        def relax(i, px, py, j):
            if d2[j] < math.inf:
                dd = (px - sx[j]) ** 2 + (py - sy[j]) ** 2
                if dd < d2[i]:
                    sx[i], sy[i], d2[i] = sx[j], sy[j], dd

        for r in range(h):
            py = (r + 0.5) * cm
            for c in range(w):
                i = r * w + c
                if d2[i] == 0.0:
                    continue
                px = (c + 0.5) * cm
                if c > 0:
                    relax(i, px, py, i - 1)
                if r > 0:
                    relax(i, px, py, i - w)
                    if c > 0:
                        relax(i, px, py, i - w - 1)
                    if c < w - 1:
                        relax(i, px, py, i - w + 1)
            for c in range(w - 2, -1, -1):
                i = r * w + c
                if d2[i] != 0.0:
                    relax(i, (c + 0.5) * cm, py, i + 1)
        for r in range(h - 1, -1, -1):
            py = (r + 0.5) * cm
            for c in range(w - 1, -1, -1):
                i = r * w + c
                if d2[i] == 0.0:
                    continue
                px = (c + 0.5) * cm
                if c < w - 1:
                    relax(i, px, py, i + 1)
                if r < h - 1:
                    relax(i, px, py, i + w)
                    if c > 0:
                        relax(i, px, py, i + w - 1)
                    if c < w - 1:
                        relax(i, px, py, i + w + 1)
            for c in range(1, w):
                i = r * w + c
                if d2[i] != 0.0:
                    relax(i, (c + 0.5) * cm, py, i - 1)
        return sx, sy, d2


def area_points(grid, polygons, fine_m=10.0):
    """Polygon area as (lon, lat, acres) points, one per grid cell it touches.

    Each polygon is rasterized on a fine local grid and its fine cells are
    summed into the coarse grid's cells, so a cell that is 30% playground
    carries 30% of a cell's acres instead of all or nothing.
    """
    acres = {}
    fine_acres = fine_m * fine_m / ACRE_M2
    for coords in polygons:
        xs = [x for poly in coords for x, _ in poly[0]]
        ys = [y for poly in coords for _, y in poly[0]]
        local = Grid((min(xs), min(ys), max(xs), max(ys)), cell_m=fine_m)
        mask = bytearray(local.n)
        local.burn(mask, coords, 1)
        for j in range(local.n):
            if mask[j]:
                r, c = divmod(j, local.w)
                rc = grid.cell(local.west + (c + 0.5) * local.dx, local.north - (r + 0.5) * local.dy)
                if rc:
                    acres[rc] = acres.get(rc, 0.0) + fine_acres
    return [(grid.west + (c + 0.5) * grid.dx, grid.north - (r + 0.5) * grid.dy, a) for (r, c), a in acres.items()]


def edge_points(polygons, spacing_m=20.0):
    """Points every spacing_m along every ring of the given MultiPolygons."""
    for coords in polygons:
        for poly in coords:
            for ring in poly:
                for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                    steps = max(1, int(math.hypot((x2 - x1) * M_PER_DEG_X, (y2 - y1) * M_PER_DEG_Y) / spacing_m))
                    for t in range(steps):
                        yield x1 + (x2 - x1) * t / steps, y1 + (y2 - y1) * t / steps


def disk_counts(grid, points, radius_m, cells):
    """For each cell index in `cells`, the summed weight of points within radius_m.

    Points are binned into grid cells; each query sums a disk of cells using
    per-row prefix sums, so the cost is one short loop per row of the disk.
    """
    rows = {}
    for lon, lat, w in points:
        rc = grid.cell(lon, lat)
        if rc:
            row = rows.setdefault(rc[0], {})
            row[rc[1]] = row.get(rc[1], 0) + w
    prefix = {}
    for r, cols in rows.items():
        acc = array("d", [0.0]) * (grid.w + 1)
        for c, w in cols.items():
            acc[c + 1] += w
        for c in range(grid.w):
            acc[c + 1] += acc[c]
        prefix[r] = acc
    R = int(radius_m / grid.cell_m)
    spans = [(dr, int(math.sqrt(R * R - dr * dr))) for dr in range(-R, R + 1)]
    out = {}
    for i in cells:
        r0, c0 = divmod(i, grid.w)
        total = 0.0
        for dr, half in spans:
            acc = prefix.get(r0 + dr)
            if acc is not None:
                total += acc[min(grid.w, c0 + half + 1)] - acc[max(0, c0 - half)]
        out[i] = total
    return out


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


def zip_access(zip_features, parks, stations, homes, tallies=None, nearby=None,
               park_walk_m=400, transit_walk_m=800, park_acres_m=800):
    """Per-ZIP park and subway access, plus point tallies.

    zip_features: GeoJSON features with a "modzcta" property.
    parks: list of MultiPolygon coordinate arrays.
    stations: list of (lon, lat).
    homes: (lon, lat, units) points saying where people live. Distances and
        nearby counts are averaged over homes, so a ZIP's power plant or rail
        yard doesn't count, and its apartment blocks count by size.
    tallies: optional {name: iterable of (lon, lat, weight)}; each ZIP gets the
        summed weight of the points that fall inside it under that name.
    nearby: optional {name: (points, radius_m)}; each ZIP gets the average,
        over its homes, of how many points lie within radius_m of a home.

    Park access comes two ways: distance to the nearest park edge, and
    "park_acres_near", the acres of parkland within park_acres_m of a home,
    which credits a big park more than a pocket playground.
    """
    grid = Grid(bbox_of(zip_features))
    zip_ids = [f["properties"]["modzcta"] for f in zip_features]
    zone = array("h", [-1]) * grid.n
    for k, f in enumerate(zip_features):
        grid.burn(zone, multipolygon(f["geometry"]), k)

    park = bytearray(grid.n)
    for coords in parks:
        grid.burn(park, coords, 1)

    n_stations = {}
    for lon, lat in stations:
        k = nearest_zone(grid, zone, lon, lat)
        if k is not None:
            n_stations[k] = n_stations.get(k, 0) + 1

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

    print("    finding nearest parks and stations…", file=sys.stderr)
    park_x, park_y, _ = grid.nearest(edge_points(parks), inside=park)
    stop_x, stop_y, _ = grid.nearest(stations)

    # Average over homes: each home's straight-line distance from its own
    # location to the nearest park edge (zero inside a park) and station.
    n = len(zip_ids)
    units, w_park, w_stop, w_near_park, w_near_stop = [0.0] * n, [0.0] * n, [0.0] * n, [0.0] * n, [0.0] * n
    home, home_zone = {}, {}
    for lon, lat, u in homes:
        rc = grid.cell(lon, lat)
        k = nearest_zone(grid, zone, lon, lat)
        if not rc or k is None:
            continue
        i = rc[0] * grid.w + rc[1]
        x, y = grid.xy(lon, lat)
        dp = 0.0 if park[i] else math.hypot(x - park_x[i], y - park_y[i])
        ds = math.hypot(x - stop_x[i], y - stop_y[i])
        units[k] += u
        w_park[k] += u * dp
        w_stop[k] += u * ds
        w_near_park[k] += u * (dp <= park_walk_m)
        w_near_stop[k] += u * (ds <= transit_walk_m)
        home[i] = home.get(i, 0) + u
        home_zone[i] = k

    # Park land as points: one per 50 m cell, weighted by the acres of park in it.
    park_cells = area_points(grid, parks)

    near = {}
    for name, (points, radius_m) in {**(nearby or {}), "park_acres_near": (park_cells, park_acres_m)}.items():
        sums = [0.0] * n
        for i, count in disk_counts(grid, points, radius_m, home).items():
            k = home_zone[i]
            if k is not None:
                sums[k] += home[i] * count
        near[name] = sums

    out = {}
    for k, z in enumerate(zip_ids):
        wt = units[k]
        if not wt:
            continue
        out[z] = {
            "homes": round(wt),
            "park_dist_m": round(w_park[k] / wt),
            "park_walk_pct": round(100 * w_near_park[k] / wt, 1),
            "subway_dist_m": round(w_stop[k] / wt),
            "subway_walk_pct": round(100 * w_near_stop[k] / wt, 1),
            "stations": n_stations.get(k, 0),
            **{name: round(sums[k] / wt, 1) for name, sums in near.items()},
            **{name: tally[k] for name, tally in counts.items()},
        }
    return out
