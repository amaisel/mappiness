#!/usr/bin/env python3
"""Recount dog licenses and 311 addresses in the existing docs/data/mappiness.geojson.

    python3 pipeline/refresh_counts.py

For when a full build isn't possible or wanted: it changes only the fields in
FIELDS, using the same functions as build.py and the file's own 311 window. It
stops without writing if the window's call totals have moved more than 0.1%
from the file's, since the addresses would then describe different calls.
"""

import datetime as dt
import json
import sys

import build

FIELDS = ["dogs", "dogs_per_1k", "noise_addresses", "noise_addrs_per_1k", "rat_addresses", "rats_per_1k"]
MAX_DRIFT = 0.001


def recount(props, members, dogs, noise, rats):
    """Set the recounted fields on one ZIP's properties, in place."""
    for total, rate, source in (("dogs", "dogs_per_1k", dogs),
                                ("noise_addresses", "noise_addrs_per_1k", noise),
                                ("rat_addresses", "rats_per_1k", rats)):
        n = int(sum(source.get(z, 0) for z in members))
        props[total], props[rate] = n, build.per_1k(n, props["pop"])


def main():
    with open(build.OUT) as fh:
        data = json.load(fh)
    meta = data["metadata"]
    props = {f["properties"]["zip"]: f["properties"] for f in data["features"]}
    members = {f["properties"]["modzcta"]: build.zip_members(f["properties"]) for f in build.zip_features(True)}
    noise_where, rat_where = build.complaint_filters(*meta["complaints_window"])

    drift = {}
    for name, where in (("noise_calls", noise_where), ("rat_calls", rat_where)):
        calls = build.grouped(build.DATASETS["311"], "incident_zip", "count(*)", where, True)
        now = {z: int(sum(calls.get(m, 0) for m in members[z])) for z in props}
        before, after = sum(p[name] for p in props.values()), sum(now.values())
        moved = {z: now[z] - p[name] for z, p in props.items() if now[z] != p[name]}
        print(f"{name}: {before:,} in the file, {after:,} now; ZIPs that differ: {moved or 'none'}")
        if sum(map(abs, moved.values())) > MAX_DRIFT * before:
            sys.exit("311 has changed too much since this file was built; run build.py instead.")
        drift[name] = [before, after]

    dogs, year, as_of = build.active_dogs(True)
    noise, rats = build.complaint_addresses(noise_where, True), build.complaint_addresses(rat_where, True)
    for z, p in props.items():
        recount(p, members[z], dogs, noise, rats)
    meta["dog_license_extract_year"], meta["dog_license_as_of"] = year, as_of
    meta["recounted"] = {"date": dt.date.today().isoformat(), "fields": FIELDS, "calls_in_file_and_at_recount": drift}
    with open(build.OUT, "w") as fh:
        json.dump(data, fh, separators=(",", ":"))


if __name__ == "__main__":
    main()
