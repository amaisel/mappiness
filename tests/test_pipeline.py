"""Unit tests for the Python pipeline's geometry and counting helpers.

Standard library only, like the pipeline itself:

    python3 -m unittest discover -s tests -p "test_*.py"

Each geometric helper is checked against a slow, obvious version of the same
calculation (brute-force distances, brute-force disk sums, analytic areas) on
small synthetic inputs, so no network or cached data is needed.
"""

import datetime as dt
import math
import os
import random
import sys
import tempfile
import unittest
from array import array
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))

import access  # noqa: E402
import build  # noqa: E402
import price_check  # noqa: E402
import refresh_counts  # noqa: E402

# A small box in Brooklyn, about 1.7 km by 1.1 km.
WEST, SOUTH, EAST, NORTH = -73.99, 40.66, -73.97, 40.67


def square(west, south, east, north):
    """A closed counter-clockwise ring."""
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


def feature(zip_code, *polygons):
    return {"properties": {"modzcta": zip_code},
            "geometry": {"type": "MultiPolygon", "coordinates": [[p] for p in polygons]}}


class GridTest(unittest.TestCase):
    def setUp(self):
        self.grid = access.Grid((WEST, SOUTH, EAST, NORTH))

    def test_cell_inside_and_outside(self):
        self.assertEqual(self.grid.cell(WEST + 1e-9, NORTH - 1e-9), (0, 0))
        self.assertIsNone(self.grid.cell(WEST - 0.01, SOUTH))
        self.assertIsNone(self.grid.cell(WEST, NORTH + 0.01))

    def test_burn_fills_area_and_leaves_holes_empty(self):
        outer = square(-73.985, 40.662, -73.975, 40.668)
        hole = square(-73.982, 40.664, -73.978, 40.666)
        g = self.grid
        out = bytearray(g.n)
        g.burn(out, [[outer, hole]], 1)
        # Every cell whose center is inside the ring and outside the hole is
        # filled, and no other cell is.
        def inside(x, y, w, s_, e, n):
            return w <= x < e and s_ <= y < n
        for i in range(g.n):
            r, c = divmod(i, g.w)
            x, y = g.west + (c + 0.5) * g.dx, g.north - (r + 0.5) * g.dy
            want = inside(x, y, -73.985, 40.662, -73.975, 40.668) and not inside(x, y, -73.982, 40.664, -73.978, 40.666)
            self.assertEqual(out[i], int(want), f"cell {r},{c}")
        # The hole's center cell is empty, a point in the ring is filled.
        r, c = g.cell(-73.980, 40.665)
        self.assertEqual(out[r * g.w + c], 0)
        r, c = g.cell(-73.984, 40.665)
        self.assertEqual(out[r * g.w + c], 1)

    def test_nearest_matches_brute_force(self):
        g = self.grid
        rng = random.Random(7)
        seeds = [(rng.uniform(WEST, EAST), rng.uniform(SOUTH, NORTH)) for _ in range(25)]
        sx, sy, d2 = g.nearest(seeds)
        seed_xy = [g.xy(lon, lat) for lon, lat in seeds]
        worst = 0.0
        for i in range(g.n):
            r, c = divmod(i, g.w)
            px, py = (c + 0.5) * g.cell_m, (r + 0.5) * g.cell_m
            exact = min(math.hypot(px - x, py - y) for x, y in seed_xy)
            # The result must point at a real seed, not an approximation.
            self.assertTrue(any(abs(sx[i] - x) < 1e-6 and abs(sy[i] - y) < 1e-6 for x, y in seed_xy))
            worst = max(worst, math.sqrt(d2[i]) - exact)
        # Vector propagation can pick a slightly farther seed in rare cells;
        # the error must stay well under one cell.
        self.assertLess(worst, 0.25 * g.cell_m)

    def test_nearest_inside_mask_is_zero(self):
        g = self.grid
        inside = bytearray(g.n)
        inside[5] = 1
        _, _, d2 = g.nearest([], inside=inside)
        self.assertEqual(d2[5], 0.0)
        self.assertTrue(all(math.isfinite(v) for v in d2))


class DiskCountsTest(unittest.TestCase):
    def test_matches_brute_force_over_cells(self):
        g = access.Grid((WEST, SOUTH, EAST, NORTH))
        rng = random.Random(11)
        points = [(rng.uniform(WEST, EAST), rng.uniform(SOUTH, NORTH), rng.randint(1, 3)) for _ in range(400)]
        cells = rng.sample(range(g.n), 40)
        radius_m = 300
        got = access.disk_counts(g, points, radius_m, cells)
        R = int(radius_m / g.cell_m)
        binned = {}
        for lon, lat, w in points:
            rc = g.cell(lon, lat)
            binned[rc] = binned.get(rc, 0) + w
        for i in cells:
            r0, c0 = divmod(i, g.w)
            expected = sum(w for (r, c), w in binned.items() if (r - r0) ** 2 + (c - c0) ** 2 <= R * R)
            self.assertEqual(got[i], expected, f"cell {i}")


class AreaPointsTest(unittest.TestCase):
    def test_acres_sum_to_polygon_area(self):
        g = access.Grid((WEST, SOUTH, EAST, NORTH))
        park = square(-73.9851, 40.6621, -73.9812, 40.6649)  # about 330 m by 310 m
        pts = access.area_points(g, [[[park]]])
        acres = sum(a for _, _, a in pts)
        expected = build.ring_area_km2(park) * 1e6 / access.ACRE_M2
        self.assertAlmostEqual(acres, expected, delta=0.03 * expected)
        # Partial cells carry partial acres: no cell exceeds a full cell.
        full_cell = g.cell_m ** 2 / access.ACRE_M2
        self.assertTrue(all(a <= full_cell + 1e-9 for _, _, a in pts))

    def test_edge_points_spacing(self):
        ring = square(-73.985, 40.662, -73.975, 40.668)
        pts = list(access.edge_points([[[ring]]], spacing_m=20.0))
        perimeter_m = 2 * (0.010 * access.M_PER_DEG_X + 0.006 * access.M_PER_DEG_Y)
        self.assertAlmostEqual(len(pts), perimeter_m / 20.0, delta=4)


class ZipAccessTest(unittest.TestCase):
    def setUp(self):
        # Two side-by-side ZIPs; a park fills the west half of the first one.
        self.zips = [feature("11215", square(-73.990, 40.660, -73.980, 40.670)),
                     feature("11217", square(-73.980, 40.660, -73.970, 40.670))]
        self.park = [[[square(-73.990, 40.660, -73.985, 40.670)]]]  # one MultiPolygon

    def test_bbox_of(self):
        self.assertEqual(access.bbox_of(self.zips), (-73.990, 40.660, -73.970, 40.670))

    def test_nearest_zone_snaps_points_in_slivers(self):
        g = access.Grid(access.bbox_of(self.zips))
        zone = array("h", [-1]) * g.n
        g.burn(zone, [[square(-73.990, 40.660, -73.982, 40.670)]], 0)
        # A point 2 cells east of the filled edge snaps back to zone 0.
        self.assertEqual(access.nearest_zone(g, zone, -73.9812, 40.665), 0)
        self.assertIsNone(access.nearest_zone(g, zone, -73.9712, 40.665))

    def test_distances_and_tallies(self):
        station = (-73.975, 40.665)
        homes = [(-73.988, 40.665, 10),   # inside the park, ZIP 11215
                 (-73.976, 40.665, 5)]    # about 85 m west of the station, ZIP 11217
        out = access.zip_access(self.zips, self.park, [station], homes,
                                tallies={"dogs": [(-73.975, 40.665, 3), (-73.989, 40.661, 1)]})
        a, b = out["11215"], out["11217"]
        self.assertEqual(a["homes"], 10)
        self.assertEqual(a["park_dist_m"], 0)
        self.assertEqual(a["park_walk_pct"], 100.0)
        self.assertEqual(b["stations"], 1)
        self.assertAlmostEqual(b["subway_dist_m"], 0.001 * access.M_PER_DEG_X, delta=2)
        self.assertEqual(b["subway_walk_pct"], 100.0)
        self.assertEqual((a["dogs"], b["dogs"]), (1, 3))
        # The home inside the park has more parkland within 800 m than the one 1 km east.
        self.assertGreater(a["park_acres_near"], b["park_acres_near"])

    def test_zip_without_homes_is_left_out(self):
        out = access.zip_access(self.zips, self.park, [], [(-73.988, 40.665, 1)])
        self.assertEqual(set(out), {"11215"})


class BuildHelpersTest(unittest.TestCase):
    def test_borough(self):
        cases = {"10001": "Manhattan", "10301": "Staten Island", "10451": "Bronx",
                 "11215": "Brooklyn", "11101": "Queens", "11691": "Queens"}
        for z, b in cases.items():
            self.assertEqual(build.borough(z), b, z)

    def test_hash_str_is_stable_64_bit(self):
        # Cache file names depend on these values, so they must not change
        # between runs or Python versions (unlike the built-in hash()).
        self.assertEqual(build.hash_str(""), 1469598103934665603)
        self.assertEqual(build.hash_str("https://example.org/a"), build.hash_str("https://example.org/a"))
        self.assertNotEqual(build.hash_str("a"), build.hash_str("b"))
        self.assertLess(build.hash_str("anything at all"), 2 ** 64)

    def test_zip_members_merges_zcta_and_label(self):
        props = {"zcta": "11211, 11249", "label": "11211,11249, 11206"}
        self.assertEqual(build.zip_members(props), ["11206", "11211", "11249"])

    def test_zip_members_adds_the_unlisted_campus_zcta(self):
        self.assertEqual(build.zip_members({"modzcta": "11432", "zcta": "11432", "label": "11432"}), ["11432", "11439"])

    def test_simplify_drops_collinear_points_and_keeps_corners(self):
        line = [[0, 0], [1, 0.0001], [2, 0], [3, 0], [3, 3]]
        self.assertEqual(build.simplify(line, tol=0.01), [[0, 0], [3, 0], [3, 3]])
        self.assertEqual(build.simplify(line, tol=0), line[:2] + line[2:])

    def test_ring_area_km2(self):
        ring = square(-73.99, 40.66, -73.98, 40.67)
        expected = (0.01 * 111.32 * math.cos(math.radians(40.7))) * (0.01 * 110.57)
        self.assertAlmostEqual(build.ring_area_km2(ring), expected, places=6)
        self.assertAlmostEqual(build.ring_area_km2(list(reversed(ring))), expected, places=6)

    def test_shrink_geometry_subtracts_holes(self):
        outer = square(-73.99, 40.66, -73.97, 40.68)
        hole = square(-73.985, 40.665, -73.975, 40.675)
        geom = {"type": "Polygon", "coordinates": [outer, hole]}
        shrunk, area = build.shrink_geometry(geom)
        self.assertEqual(shrunk["type"], "MultiPolygon")
        self.assertEqual(len(shrunk["coordinates"][0]), 2)
        self.assertAlmostEqual(area, build.ring_area_km2(outer) - build.ring_area_km2(hole), places=9)


class CountsTest(unittest.TestCase):
    def test_active_dogs_uses_the_extracts_last_issue_date(self):
        calls = []

        def fake(dataset, refresh=False, **params):
            calls.append(params)
            if "extract_year" in params["select"]:
                return [{"extract_year": "2026", "d": "2025-12-31T00:00:00.000"}]
            return [{"zip": "11215", "n": "12"}]

        with mock.patch.object(build, "soql", fake):
            self.assertEqual(build.active_dogs(), ({"11215": 12.0}, "2026", "2025-12-31"))
        self.assertEqual(calls[-1]["where"], "extract_year = '2026' AND licenseexpireddate >= '2025-12-31'")

    def test_addresses_differing_only_in_spacing_count_once(self):
        rows = [{"zip": "10023", "address": "69 WEST 68 STREET"},
                {"zip": "10023", "address": "69 WEST   68 STREET"},
                {"zip": "10023", "address": " 71 WEST 68 STREET"},
                {"zip": "10024", "address": "69 WEST 68 STREET"},
                {"zip": "10023", "address": "  "}, {"zip": "10023"}, {"address": "1 MAIN STREET"}]
        self.assertEqual(build.distinct_addresses(rows), {"10023": 2, "10024": 1})

    def test_recount_changes_only_its_fields(self):
        before = {"zip": "11215", "pop": 2000, "noise_calls": 9, "dogs": 0, "dogs_per_1k": 0}
        props = dict(before)
        refresh_counts.recount(props, ["11215", "11249"], {"11215": 30.0, "11249": 10.0, "10001": 5.0}, {"11215": 4}, {})
        self.assertEqual((props["dogs"], props["dogs_per_1k"]), (40, 20.0))
        self.assertEqual((props["noise_addresses"], props["noise_addrs_per_1k"]), (4, 2.0))
        self.assertEqual((props["rat_addresses"], props["rats_per_1k"]), (0, 0.0))
        self.assertEqual({k for k in props if props[k] != before.get(k)}, set(refresh_counts.FIELDS))

    def test_street_trees_leaves_out_park_and_unplaced_trees(self):
        def tree(space, lon=-73.98):
            return {"plantingspaceglobalid": space, "location": {"type": "Point", "coordinates": [lon, 40.7]}}

        trees = [tree("street"), tree("park"), tree("missing"), {"plantingspaceglobalid": "street"}, tree("street", -73.9)]
        self.assertEqual(build.street_trees(trees, [{"globalid": "street"}]), [(-73.98, 40.7, 1), (-73.9, 40.7, 1)])

    def test_acs_population_keeps_zctas_and_city_block_groups(self):
        lines = ["GEO_ID|B01003_E001|B01003_M001", "0100000US|334922499|-1", "860Z200US11215|70000|900",
                 "1500000US360470001001|1200|90", "1500000US360590001001|1300|90"]
        self.assertEqual(build.acs_population(lines), ({"11215": 70000}, {"360470001001": 1200}))

    def test_city_population_counts_only_city_blocks_of_border_zctas(self):
        q, n = "360810001001", "360590001001"  # block groups in Queens and Nassau
        xwalk = [(q + "001", "36081", "11001"), (q + "002", "36081", "11004"), (n + "001", "36059", "11001")]
        units = {q + "001": 30, q + "002": 70}
        self.assertEqual(build.city_population({"11001": 25000, "11004": 900}, {q: 1000}, xwalk, units),
                         {"11001": 300, "11004": 900})

    def test_cached_downloads_keep_their_own_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "old.json")
            open(path, "w").close()
            then = dt.datetime(2026, 1, 15, 12)
            os.utime(path, (then.timestamp(),) * 2)
            with mock.patch.object(build, "CACHE", tmp), mock.patch.object(build, "DOWNLOADED", set()) as seen:
                build.fetch("https://example.org/old", "old.json")
                self.assertEqual(seen, {then.date()})


class PriceCheckTest(unittest.TestCase):
    def test_index_compares_within_type_and_drops_bulk_deals(self):
        sales = [("A", "condo", 200, ("a", i)) for i in range(5)] + [("B", "condo", 100, ("b", i)) for i in range(6)]
        bulk = [("A", "condo", 10_000, "one deal")] * price_check.BULK
        index = price_check.price_index(sales + bulk)
        self.assertAlmostEqual(index["A"], math.log(2))
        self.assertAlmostEqual(index["B"], 0)

    def test_percentiles_give_ties_the_same_middle_rank(self):
        self.assertEqual(price_check.percentiles({"a": 1, "b": 2, "c": 2, "d": 9, "e": None}),
                         {"a": 12.5, "b": 50, "c": 50, "d": 87.5})


if __name__ == "__main__":
    unittest.main()
