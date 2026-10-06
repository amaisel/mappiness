# mappiness

**Which NYC ZIP code would make you happiest?** Mappiness scores all 177 NYC ZIP codes on eight things [NYC Open Data](https://opendata.cityofnewyork.us/) and the [MTA](https://data.ny.gov/) can measure. You set how much each one matters and the map re-ranks the city as you drag.

| | Factor | Metric | Source |
|---|---|---|---|
| **T** | Street trees | living street trees per km² | [2015 Street Tree Census](https://data.cityofnewyork.us/d/uvpi-gqnh) |
| **D** | Dogs | active dog licenses per 1,000 residents | [NYC Dog Licensing](https://data.cityofnewyork.us/d/nu7n-tubp) |
| **F** | Restaurants | open restaurants per km² | [DOHMH Restaurant Inspections](https://data.cityofnewyork.us/d/43nn-pn8j) |
| **Q** | Quiet | *fewer* distinct addresses with 311 noise complaints per 1,000 residents (last 12 months) | [311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9) |
| **R** | No rats | *fewer* 311 rodent complaints per 1,000 residents (last 12 months) | [311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9) |
| **P** | Parks | *shorter* distance from the average home to a park of 1+ acre | [Parks Properties](https://data.cityofnewyork.us/d/enfh-gkve), [PLUTO](https://data.cityofnewyork.us/d/64uk-42ks) |
| **C** | Low crime | *fewer* reported felonies (trailing 12 months) per 1,000 daytime population, per 1,000 residents, or per km², which you pick on the page | [NYPD Complaints, current](https://data.cityofnewyork.us/d/5uac-w243) + [historic](https://data.cityofnewyork.us/d/qgea-i56i); [Census LODES](https://lehd.ces.census.gov/data/#lodes) for jobs |
| **S** | Subway | *shorter* distance from the average home to a subway or Staten Island Railway station | [MTA Subway Stations](https://data.ny.gov/d/39hk-dx4f) |

Boundaries and population estimates come from [Modified ZIP Code Tabulation Areas (MODZCTA)](https://data.cityofnewyork.us/d/pri4-ifjk). Each ZIP is labeled with the neighborhood that holds most of its street trees.

## Finding a neighborhood

Below the sliders you can search by neighborhood or ZIP, filter to a borough, and sort the list by your overall score, by any single factor, or by name, best or worst first. The map dims ZIPs that don't match and zooms to the ones that do.

Search matches a ZIP's main neighborhood name, every neighborhood holding at least 10% of its street trees, and a short list of everyday names the official labels miss, such as Hell's Kitchen, Bed-Stuy, FiDi and LIC (`AKA` and `ZIP_AKA` in `pipeline/build.py`).

## How the score works

Each factor becomes a **percentile rank** across the city's ZIPs, so 90 means "better than 90% of ZIPs" (Quiet and No rats are flipped, so fewer complaints rank higher). Your score is the weighted average of those percentiles using your slider weights. The map colors ZIPs by where that score ranks, in seven bands.

Percentiles keep any single factor's outliers from dominating. That matters most for noise: one Bronx address logged about 68,000 noise complaints in the last year. For that reason the noise metric counts *addresses that complained* rather than total complaints.

### Crime

The NYPD publishes complaints in two datasets: the current year to date, updated quarterly, and a historic file covering earlier years. The pipeline takes the latest report date in the current dataset and pulls the 12 months before it from both files. The API groups felony and misdemeanor complaints by location, and each location goes to the ZIP containing it on the same 50 m grid used for parks. A point that geocodes into a gap between ZIP polygons, which often happens on boundary streets, goes to the nearest ZIP within 200 m. Felonies drive the score; misdemeanors appear on each ZIP's card.

Crime has three measures, chosen with a toggle under the Low crime slider:

- **Daytime population** (default): felonies per 1,000 people who are in the ZIP during the workday. That is residents, minus residents who commute out to a job, plus everyone whose job is in the ZIP, the same approach as the Census Bureau's commuter-adjusted population. Job counts come from the Census Bureau's [LODES](https://lehd.ces.census.gov/data/#lodes) 2023 data (version 8.4): primary jobs by workplace (WAC) and by home (RAC), placed into ZIPs by census-block location. Citywide this gives 9.2 million people by day against 8.4 million residents.
- **Residents:** felonies per 1,000 residents. Business districts score worst because their crime is divided among few residents. Midtown's 10018 has 146 felonies per 1,000 residents but only 10 per 1,000 daytime population.
- **Per km²:** felonies per square kilometer, however many people are there.

### Park and subway distances

`pipeline/access.py` draws the city on a 50 m grid. It fills in every ZIP and every qualifying park, marks every station, and runs a distance transform so each grid cell knows how far it is to the nearest park or station. A ZIP's figure is the average over its **homes**: residential units from [PLUTO](https://data.cityofnewyork.us/d/64uk-42ks), the city's tax-lot database, totaled per tax block and ZIP (3.7 million units). Weighting by homes matters. An earlier version averaged over all land, so power plants, rail yards and industrial waterfront counted as much as apartment blocks. Moving to homes lifted Park Slope's park percentile from 21 to 56 and Greenpoint's from 22 to 72.

A park qualifies if it is at least 1 acre and is a place you'd actually go: a flagship, community or neighborhood park, nature area, playground, ballfield, waterfront park, historic house park or garden. Parkway margins, traffic triangles, medians and lots don't count. The distance search runs across the whole city, so a park just over a ZIP line counts for the neighbors. That matters because ZIP boundaries usually leave out big parks; Prospect Park sits outside the Park Slope ZIP. The card on each ZIP also shows the share of the ZIP within 400 m of a park (about a 5-minute walk) and within 800 m of a station (about 10 minutes).

### How sure are these numbers?

The source counts are solid, and each checks out against an independent total. The scores depend more on choices about how to measure, and some sources carry known biases.

| Factor | Data | Main uncertainty |
|---|---|---|
| Restaurants | Current, open restaurants only | Per km² of the whole ZIP, so industrial land dilutes it |
| Subway | Exact station locations | Straight-line, not walking routes or service frequency |
| Parks | Rasterized park area is 103 km² against 104 km² of listed acreage | The park definition: allowing parks of 0.5 acre or any size moves the median ZIP 6–8 percentile points (rank correlation 0.92–0.95). Nearest-park distance ignores park size, so a ZIP on the edge of a big park, like Astoria, can still rank low |
| Low crime | Totals reconcile to the source within 0.05% | The denominator (residents, daytime population or km²) changes rankings more than anything else; reporting and enforcement patterns |
| Street trees | Complete census, but from 2015 | Age, and per km² of the whole ZIP |
| Quiet, No rats | Complete 311 records | Measures who calls 311, not only noise or rats; one building can generate tens of thousands of calls |
| Dogs | Licensed dogs only | Licensing is far from universal, and compliance likely varies by neighborhood |

Population figures (2014–2018 ACS) carry their own margins of error, especially in small ZIPs.

## Run it

```sh
python3 pipeline/build.py            # fetch + aggregate -> docs/data/mappiness.geojson
python3 -m http.server -d docs 8000  # open http://localhost:8000
```

The pipeline uses only the Python standard library. All aggregation happens server-side via SoQL `GROUP BY` queries, so it downloads a few hundred KB of counts plus the boundary file. The 311 queries take a minute or two. API responses are cached in `pipeline/.cache/`; pass `--refresh` to refetch, or `--end YYYY-MM-DD` to pick the end of the 12-month 311 window. Set `SOCRATA_APP_TOKEN` to avoid throttling.

`docs/` is a static site with no build step (d3 comes from cdnjs), so you can serve it with GitHub Pages by setting Pages to deploy from `/docs`.

## Caveats

- Daytime population counts commuters but not tourists, shoppers or nightlife crowds, so Times Square, SoHo and similar areas still look worse than they would with a true visitor count. LODES leaves out self-employed workers, and residents (2014–2018) and jobs (2023) come from different years. Complaint data also reflects reporting and enforcement patterns, not only what happened.
- Park and subway distances are straight lines. Real walks are longer, especially where highways, rail yards or water get in the way.
- Parks cover NYC Parks property only. Federal parkland in Gateway National Recreation Area, such as Jacob Riis Park and Floyd Bennett Field, isn't in the dataset, so the western Rockaways score lower than a visitor might expect.
- The 2015 census is still the latest complete street-tree count. The 2025 TreesCount has surveyed park trees so far, and the citywide street-tree survey is planned for 2027.
- Dog licenses undercount dogs, since many owners never license them. Treat the dog metric as relative, not as a dog census.
- 311 measures complaints, not conditions. Neighborhoods differ in how readily residents call 311.
- MODZCTA population estimates are from the 2014–2018 ACS.
