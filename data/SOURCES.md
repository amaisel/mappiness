# Data sources

| File | Contents | Vintage | Source |
|---|---|---|---|
| `us-states.geojson` | State/territory boundary polygons (52 features: 50 states + DC + Puerto Rico) | 2014 cartographic boundaries | [PublicaMundi/MappingAPI](https://github.com/PublicaMundi/MappingAPI/blob/master/data/geojson/us-states.json), derived from US Census Bureau cartographic boundary files |
| `raw_population_2014.csv` | Population by state | 2014 estimate | [plotly/datasets](https://github.com/plotly/datasets/blob/master/2014_usa_states.csv), Census Bureau-derived |
| `raw_income_2015.csv` | Median household income, by county and state (state-level rows have FIPS ending `000`) | 2015, ACS 5-year estimate | [pri-data/50-states](https://github.com/pri-data/50-states/blob/master/data/income-counties-states-national.csv) — note: this file uses old Mac-style bare `\r` line endings; `scripts/build_data.py` handles that. |
| `state_data.json` | **Generated** — merged population + income, keyed by state name | — | Built by `scripts/build_data.py` from the two files above |

## Why these vintages

This environment's network egress blocks `api.census.gov` and `wikipedia.org`
directly, but allows fetching from `raw.githubusercontent.com`. These three
files are the most recent, cleanly-structured, state-level datasets available
through that path at the time this project was scaffolded (September 2026).
They're real Census-derived figures, not fabricated — just not current-year.

## Refreshing with current data

The Census Bureau's own APIs are free and don't require this restriction
outside a network-limited sandbox:

- Population: [PEP API](https://www.census.gov/data/developers/data-sets/popest-popproj/popest.html), e.g. `https://api.census.gov/data/2024/pep/population?get=NAME,POP_2024&for=state:*`
- Income: [ACS API](https://www.census.gov/data/developers/data-sets/acs-5year.html), e.g. `https://api.census.gov/data/2023/acs/acs5?get=NAME,B19013_001E&for=state:*`

Pull fresh CSVs from those endpoints, drop them in as replacements for the
`raw_*.csv` files (matching the column names `scripts/build_data.py`
expects, or adjust the script), and re-run:

```bash
python3 scripts/build_data.py
```
