#!/usr/bin/env python3
"""Rank-correlate the ZIP scores with 2024-2025 home sale prices.

    python3 pipeline/price_check.py

The price index compares each ZIP's median sale with the citywide median for
the same housing type, then averages the types (in logs, weighted by sales).
Scores use equal weights and the page's default measures.
"""

import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from statistics import correlation, median

import build

SALES = "w2pb-icbu"  # Department of Finance annualized sales, NYC Open Data
HOUSING = {"01": "one-family", "02": "two-family", "03": "three-family", "09": "co-op", "10": "co-op", "17": "co-op",
           "04": "condo", "12": "condo", "13": "condo", "15": "condo"}
MIN_PRICE = 100_000  # below this it's mostly transfers within families, not market sales
BULK = 4  # this many rows with one price, date and block are one deal listed unit by unit
MIN_SALES = 5  # per housing type in a ZIP

# Default measures: field and direction, as in docs/index.html.
FACTORS = {"trees": ("trees_near_home", 1), "dogs": ("dogs_per_1k", 1), "restaurants": ("food_near_home", 1),
           "quiet": ("noise_addrs_per_1k", -1), "no rats": ("rats_per_1k", -1), "parks": ("park_acres_near", 1),
           "low crime": ("felonies_per_1k_day", -1), "subway": ("subway_dist_m", -1)}


def price_index(sales, min_sales=MIN_SALES):
    """{zip: log price relative to the city}, from (zip, type, price, deal) rows."""
    size = Counter(deal for *_, deal in sales)
    by_type, by_zip = defaultdict(list), defaultdict(lambda: defaultdict(list))
    for z, kind, price, deal in sales:
        if size[deal] < BULK:
            by_type[kind].append(price)
            by_zip[z][kind].append(price)
    city = {kind: median(prices) for kind, prices in by_type.items()}
    index = {}
    for z, kinds in by_zip.items():
        rows = [(len(p), math.log(median(p) / city[kind])) for kind, p in kinds.items() if len(p) >= min_sales]
        if rows:
            index[z] = sum(n * x for n, x in rows) / sum(n for n, _ in rows)
    return index


def percentiles(values):
    """Mid-rank percentile of each value, None left out (same rule as docs/score.mjs)."""
    ranked = sorted(v for v in values.values() if v is not None)
    return {z: 50 * (bisect_left(ranked, v) + bisect_right(ranked, v)) / len(ranked)
            for z, v in values.items() if v is not None}


def rank_correlation(a, b):
    zips = sorted(set(a) & set(b))
    a, b = percentiles({z: a[z] for z in zips}), percentiles({z: b[z] for z in zips})
    return correlation([a[z] for z in zips], [b[z] for z in zips])


def main():
    with open(build.OUT) as fh:
        props = {f["properties"]["zip"]: f["properties"] for f in json.load(fh)["features"]}
    home = {m: f["properties"]["modzcta"] for f in build.zip_features() for m in build.zip_members(f["properties"])}
    rows = build.soql(SALES, select="zip_code, building_class_category as kind, sale_price, sale_date, borough, block",
                      where=f"sale_date >= '2024-01-01' AND sale_date < '2026-01-01' AND sale_price >= {MIN_PRICE}",
                      limit=500_000)
    sales = [(home[r["zip_code"]], HOUSING[r["kind"][:2]], float(r["sale_price"]),
              (r["sale_price"], r["sale_date"], r["borough"], r["block"]))
             for r in rows if r.get("zip_code") in home and r.get("kind", "")[:2] in HOUSING]
    index = price_index(sales)

    pct = {}
    for name, (field, way) in FACTORS.items():
        raw = percentiles({z: p[field] for z, p in props.items()})
        pct[name] = {z: v if way > 0 else 100 - v for z, v in raw.items()}
    score = {}
    for z in props:
        got = [pct[name][z] for name in FACTORS if z in pct[name]]
        if len(got) >= len(FACTORS) / 2:
            score[z] = sum(got) / len(got)

    print(f"{len(sales):,} sales, {len(index)} ZIPs with a price index")
    for name, values in {"score": score, **pct}.items():
        print(f"{name:12} {rank_correlation(values, index):+.2f}")


if __name__ == "__main__":
    main()
