# mappiness

**Which NYC ZIP code would make you happiest?** Mappiness scores all 177 NYC ZIP codes on five things [NYC Open Data](https://opendata.cityofnewyork.us/) can measure. You set how much each one matters and the map re-ranks the city as you drag.

| | Factor | Metric | Source |
|---|---|---|---|
| **T** | Street trees | living street trees per km² | [2015 Street Tree Census](https://data.cityofnewyork.us/d/uvpi-gqnh) |
| **D** | Dogs | active dog licenses per 1,000 residents | [NYC Dog Licensing](https://data.cityofnewyork.us/d/nu7n-tubp) |
| **F** | Restaurants | open restaurants per km² | [DOHMH Restaurant Inspections](https://data.cityofnewyork.us/d/43nn-pn8j) |
| **Q** | Quiet | *fewer* distinct addresses with 311 noise complaints per 1,000 residents (last 12 months) | [311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9) |
| **R** | No rats | *fewer* 311 rodent complaints per 1,000 residents (last 12 months) | [311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9) |

Boundaries and population estimates come from [Modified ZIP Code Tabulation Areas (MODZCTA)](https://data.cityofnewyork.us/d/pri4-ifjk). Each ZIP is labeled with the neighborhood that holds most of its street trees.

## How the score works

Each factor becomes a **percentile rank** across the city's ZIPs, so 90 means "better than 90% of ZIPs" (Quiet and No rats are flipped, so fewer complaints rank higher). Your score is the weighted average of those percentiles using your slider weights. The map colors ZIPs by where that score ranks, in seven bands.

Percentiles keep any single factor's outliers from dominating. That matters most for noise: one Bronx address logged about 68,000 noise complaints in the last year. For that reason the noise metric counts *addresses that complained* rather than total complaints.

## Run it

```sh
python3 pipeline/build.py            # fetch + aggregate -> docs/data/mappiness.geojson
python3 -m http.server -d docs 8000  # open http://localhost:8000
```

The pipeline uses only the Python standard library. All aggregation happens server-side via SoQL `GROUP BY` queries, so it downloads a few hundred KB of counts plus the boundary file. The 311 queries take a minute or two. API responses are cached in `pipeline/.cache/`; pass `--refresh` to refetch, or `--end YYYY-MM-DD` to pick the end of the 12-month 311 window. Set `SOCRATA_APP_TOKEN` to avoid throttling.

`docs/` is a static site with no build step (d3 comes from cdnjs), so you can serve it with GitHub Pages by setting Pages to deploy from `/docs`.

## Caveats

- The 2015 census is still the latest complete street-tree count. The 2025 TreesCount has surveyed park trees so far, and the citywide street-tree survey is planned for 2027.
- Dog licenses undercount dogs, since many owners never license them. Treat the dog metric as relative, not as a dog census.
- 311 measures complaints, not conditions. Neighborhoods differ in how readily residents call 311.
- MODZCTA population estimates are from the 2014–2018 ACS.
