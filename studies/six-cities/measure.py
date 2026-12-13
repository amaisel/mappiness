import csv
import math
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely as s
from PIL import Image, ImageDraw

from terrain import samples

city = sys.argv[1]
cache = Path(".cache")
out = Path("data")
out.mkdir(exist_ok=True)
sheet = Image.new("RGB", (480 * 6, 480 * 4))
anchors, xy, origin, scale, points, shapes, stamp, sha = pickle.load(
    open(cache / (city + ".pkl"), "rb")
)
trees = {k: s.STRtree(v) for k, v in shapes.items()}


def query(k, bbox):
    if k not in trees:
        return np.array([], dtype=object)
    return shapes[k][trees[k].query(bbox)]


pts = {}
for key, items in points.items():
    seen = defaultdict(list)
    p = []
    for x, y, n in items:
        pos = (np.array([x, y]) - origin) * scale
        if n and any(np.linalg.norm(pos - q) < 25 for q in seen[n.casefold()]):
            continue
        if n:
            seen[n.casefold()].append(pos)
        p.append(pos)
    pts[key] = np.array(p)
records = []
variants = {
    "base": (0, 0, 600),
    "small": (0, 0, 450),
    "large": (0, 0, 800),
    "north": (0, 150, 600),
    "south": (0, -150, 600),
    "east": (150, 0, 600),
    "west": (-150, 0, 600),
}
for num, (a, center) in enumerate(zip(anchors, xy)):
    x, y = center
    bb = s.box(x - 950, y - 950, x + 950, y + 950)
    geom = {
        k: query(k, bb)
        for k in ["green", "built", "street", "water", "coast", "height"]
    }
    water = query("water", s.box(x - 1700, y - 1700, x + 1700, y + 1700))
    major = np.r_[
        water[s.area(water) >= 10000],
        query("coast", s.box(x - 1700, y - 1700, x + 1700, y + 1700)),
    ]
    # An 8 m lattice estimates surface coverage and counts overlapping polygons only once.
    grid = np.mgrid[-800:801:8, -800:801:8].reshape(2, -1).T
    gp = s.points(grid + center)
    cover = {}
    for k in ["green", "built"]:
        cover[k] = np.zeros(len(grid), bool)
        cover[k][s.STRtree(geom[k]).query(gp, predicate="within")[0]] = True
    # Sample street segments at equal subintervals of at most 10 m, preserving total length.
    coords, idx = s.get_coordinates(geom["street"], return_index=True)
    d = np.diff(coords, axis=0)
    ok = (np.diff(idx) == 0) & (np.linalg.norm(d, axis=1) > 0)
    d = d[ok]
    start = coords[:-1][ok]
    length = np.linalg.norm(d, axis=1)
    n = np.ceil(length / 10).astype(int)
    seg = np.repeat(np.arange(len(n)), n)
    w = (length / n)[seg]
    fraction = (np.arange(len(seg)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[seg]
    roads = start[seg] + fraction[:, None] * d[seg] - center
    angle = np.exp(4j * np.arctan2(d[:, 1], d[:, 0]))[seg]
    gx, gy, z = samples(float(a["lon"]), float(a["lat"]), scale)
    entry = dict(**a, id=city + str(num), date=stamp[:10])
    for var, (u, v, r) in variants.items():
        origin2 = center + [u, v]
        mask = lambda arr: (arr[:, 0] - u) ** 2 + (arr[:, 1] - v) ** 2 <= r * r
        q = mask(grid)
        sel = mask(roads)
        sqkm = math.pi * (r / 1000) ** 2
        fields = {
            k: int(np.sum(mask(pts[k] - center)))
            for k in ["food", "cafe", "bars", "retail", "culture"]
        }
        fields["rail"] = float(np.min(np.linalg.norm(pts["rail"] - origin2, axis=1)))
        fields["green"] = 100 * cover["green"][q].mean()
        fields["water"] = min(
            1500, float(s.distance(major, s.Point(*origin2)).min(initial=1500))
        )
        relief = z[(gx - u) ** 2 + (gy - v) ** 2 <= r * r]
        fields["relief"] = np.percentile(relief, 90) - np.percentile(relief, 10)
        fields["built"] = 100 * cover["built"][q].mean()
        fields["streets"] = w[sel].sum() / 1000 / sqkm
        fields["grid"] = 100 * abs(np.average(angle[sel], weights=w[sel]))
        if var == "base":

            def count(k):
                return int((s.distance(geom[k], s.Point(*center)) <= r).sum())

            fields["buildings"] = count("built")
            fields["heights"] = count("height")
        records.append(
            dict(
                **entry,
                variant=var,
                **{k: round(float(v), 3) for k, v in fields.items()},
            )
        )
    # All thumbnails use a 1,200 m square and a circular crop in the viewer.
    N = 480
    im = Image.new("RGB", (N, N), "#f6f1e5")
    brush = ImageDraw.Draw(im)

    def path(g):
        coords = (s.get_coordinates(g) - center) * [N / 1200, -N / 1200] + N / 2
        return list(map(tuple, coords.astype(int)))

    for k, col in [("water", "#82c7ed"), ("green", "#9fcdb1"), ("built", "#bbafa1")]:
        for poly in s.get_parts(geom[k]):
            if poly.geom_type != "Polygon":
                continue
            brush.polygon(path(poly.exterior), fill=col)
            for ring in poly.interiors:
                brush.polygon(path(ring), fill="#f6f1e5")
    for line in geom["coast"]:
        brush.line(path(line), fill="#2e8ec4", width=4)
    for line in geom["street"]:
        brush.line(path(line), fill="#405469", width=2)
    for k in ["food", "cafe", "bars", "culture", "retail"]:
        # Draw the venues counted in the base 600 m circle. The variant loop's
        # mask is left set to the last variant (150 m west), so don't reuse it.
        rel = pts[k] - center
        for px, py in rel[(rel**2).sum(axis=1) <= 600**2] * [
            N / 1200,
            -N / 1200,
        ] + N / 2:
            brush.ellipse(
                [px - 3, py - 3, px + 3, py + 3], fill="#dc5134", outline="white"
            )
    sheet.paste(im, ((num % 6) * N, (num // 6) * N))
# One lossless 6 × 4 sprite per city. Only two cities load for a comparison.
sheet.quantize(colors=16).save(
    Path("../../docs/six-cities/maps") / (city + ".png"), optimize=True
)
with open(out / (city + ".csv"), "w") as f:
    writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
print(sha, city + ".pbf")
print(city, "done", len(records))
