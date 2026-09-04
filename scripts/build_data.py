#!/usr/bin/env python3
"""
Build data/state_data.json from the vendored raw sources in data/.

Sources (see data/SOURCES.md for provenance and links):
  - data/raw_population_2014.csv   Census-derived state population estimates, 2014
  - data/raw_income_2015.csv       Median household income by state, 2015 ACS
                                    5-year estimate (PRI/NPR "50 states" project,
                                    Mac-style '\\r' line endings -- handled below)

Output:
  - data/state_data.json  [{name, abbr, population, median_income}, ...]
    keyed by full state name so it joins directly against
    data/us-states.geojson's `properties.name`.

Re-run this after replacing either raw CSV with a fresher pull (e.g. from
the Census Bureau's PEP and ACS APIs -- see README.md "Refreshing data").
"""
import csv
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_population():
    pop = {}
    with open(DATA_DIR / "raw_population_2014.csv", newline="") as f:
        for row in csv.DictReader(f):
            pop[row["State"]] = int(float(row["Population"]))
    return pop


def load_income():
    # This file uses old Mac-style bare '\r' line endings, so csv.reader
    # (which splits on '\r\n'/'\n') sees it as one giant line. Split it
    # ourselves first.
    with open(DATA_DIR / "raw_income_2015.csv", newline="") as f:
        raw = f.read()
    lines = [line for line in raw.split("\r") if line]
    reader = csv.reader(lines)
    header = next(reader)
    idx = {name: i for i, name in enumerate(header)}

    income = {}
    for row in reader:
        fips = row[idx["fips"]]
        # State-level aggregate rows are FIPS "SS000"; county rows aren't.
        if len(fips) == 5 and fips.endswith("000") and fips != "00000":
            state_name = row[idx["county"]]
            income[state_name] = round(float(row[idx["income-2015"]]))
    return income


def main():
    geo = json.loads((DATA_DIR / "us-states.geojson").read_text())
    geo_names = {f["properties"]["name"] for f in geo["features"]}

    population = load_population()
    income = load_income()

    merged = []
    for name in sorted(geo_names):
        entry = {"name": name}
        if name in population:
            entry["population"] = population[name]
        if name in income:
            entry["median_income"] = income[name]
        merged.append(entry)

    missing_pop = sorted(geo_names - population.keys())
    missing_income = sorted(geo_names - income.keys())
    if missing_pop:
        print(f"No population figure for: {', '.join(missing_pop)}")
    if missing_income:
        print(f"No income figure for: {', '.join(missing_income)}")

    out_path = DATA_DIR / "state_data.json"
    out_path.write_text(json.dumps(merged, indent=2) + "\n")
    print(f"Wrote {len(merged)} states to {out_path}")


if __name__ == "__main__":
    main()
