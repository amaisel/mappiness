# mappiness

An interactive choropleth map of U.S. Census data, state by state. Pick a
metric from the dropdown, hover a state for its value.

Static site: no build step, no server-side code, no API keys.

## Running it

Any static file server works — the browser needs to `fetch()` the local
`data/*.json`/`.geojson` files, which won't load from a bare `file://` URL
in most browsers.

```bash
python3 -m http.server 8000
# then open http://localhost:8000
```

## How it's put together

```
index.html      Page shell, loads Leaflet + the scripts below
style.css       Layout and theme (light/dark aware)
metrics.js      Registry of available metrics (label, color scale, formatter)
app.js          Leaflet setup: loads data, joins it to the map, renders
                the choropleth, tooltip, and legend
data/
  us-states.geojson         State/territory boundary polygons
  raw_population_2014.csv   Vendored raw source
  raw_income_2015.csv       Vendored raw source
  state_data.json           Generated: population + income merged by state
  SOURCES.md                Where every file came from and its vintage
scripts/
  build_data.py   Regenerates state_data.json from the raw_*.csv files
```

The boundaries and metric values are joined at render time by state name
(`data/us-states.geojson`'s `properties.name` against `state_data.json`'s
`name`) — nothing is baked together ahead of time except via `build_data.py`.

## Adding a metric

1. Get a state-level CSV/JSON for the new metric (see `data/SOURCES.md` for
   how to pull straight from the Census API).
2. Extract state-level rows into a `raw_*.csv` in `data/`, following the
   pattern of the existing ones.
3. Add a loader function to `scripts/build_data.py` and merge its output
   into `state_data.json`.
4. Add an entry to the `METRICS` array in `metrics.js` — pick a key that
   matches the field name you just added, a label, a vintage string, a
   `format()` function, and a 6-step color scale.

That's it — `app.js` reads `METRICS` to populate the dropdown and doesn't
need to change.

## Data vintage

Currently: population (2014) and median household income (2015, ACS 5-year
estimate). See `data/SOURCES.md` for exact provenance and for pulling
current-year figures from the Census Bureau's own APIs — this scaffold used
the most recent state-level data reachable from the network this project was
built in, not necessarily the most recent data available today.

## Possible next steps

- More metrics: poverty rate, unemployment, education attainment, population
  density (needs land area per state).
- County-level granularity (the income source already has it — `raw_income_2015.csv`
  has ~3,100 county rows sitting unused).
- A time slider if multiple years get vendored for the same metric.
