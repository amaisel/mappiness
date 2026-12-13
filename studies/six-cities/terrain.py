import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from PIL import Image

cache = Path(".cache")


def tile_coords(lon, lat):
    return 4096 * (lon + 180) / 360, 2048 * (
        1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi
    )


def download(ab):
    a, b = ab
    path = cache / f"{a}-{b}.png"
    if not path.exists():
        url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{a}/{b}.png"
        for i in range(3):
            try:
                buf = urlopen(url, timeout=15).read()
                assert buf.startswith(b"\x89PNG")
                path.write_bytes(buf)
                break
            except Exception:
                if i == 2:
                    raise
    return (
        np.asarray(Image.open(path), float)[:, :, :3] @ np.array([256, 1, 1 / 256])
        - 32768
    )


def samples(lon, lat, scale):
    x, y = np.mgrid[-1000:1001:35, -1000:1001:35].reshape(2, -1)
    a, b = tile_coords(lon + x / scale[0], lat + y / scale[1])
    z = np.zeros(a.size)
    for ab in np.unique(np.stack([a, b]).astype(int).T, axis=0):
        i, j = ab
        tile = download((i, j))
        mask = (a.astype(int) == i) & (b.astype(int) == j)
        z[mask] = tile[
            ((b[mask] - j) * 256).astype(int), ((a[mask] - i) * 256).astype(int)
        ]
    return x, y, z


if __name__ == "__main__":
    tiles = set()
    for row in csv.DictReader(open("anchors.csv")):
        for i in [-0.02, 0.02]:
            for j in [-0.011, 0.011]:
                a, b = tile_coords(float(row["lon"]) + i, float(row["lat"]) + j)
                tiles.add((int(a), int(b)))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, sorted(tiles)))
    print(len(tiles), "tiles")
