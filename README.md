# mappiness

[![Tests](https://github.com/amaisel/mappiness/actions/workflows/test.yml/badge.svg)](https://github.com/amaisel/mappiness/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Which NYC neighborhood fits your priorities?** Mappiness scores 177 NYC modified ZIP areas (MODZCTAs) on eight things [NYC Open Data](https://opendata.cityofnewyork.us/) and the [MTA](https://data.ny.gov/) can measure. You set how much each one matters and the map re-ranks the city as you drag.

**[Open the map →](https://amaisel.github.io/mappiness/)** · [Six-city study](https://amaisel.github.io/mappiness/six-cities/)

[![Sample neighborhood street-grid tiles from the six-city study (New York)](docs/six-cities/maps/NewYork.png)](https://amaisel.github.io/mappiness/six-cities/)

**Try a decision:** Suppose you are comparing Park Slope with a neighborhood in
Manhattan. Open Neighborhood twins, select Park Slope-Gowanus (ZIP 11215)
as the starting neighborhood, then choose Manhattan under Find twins in.
Use Balanced weights with the default measures (Acres nearby and Daytime pop.). In the checked-in data,
10024 on the Upper West Side is the best cross-borough match at 90%.
Compare factor profiles: both have about 19 dog licenses per 1,000
residents, but average nearby parkland differs (48.6 vs. 121 acres). Change
the weights to see how your priorities change the ranking. The score is a
comparison of measured factors, not a recommendation about where to live.

**Results**

- **[Six-city study](studies/six-cities/README.md):** which neighborhood in London, Paris, Berlin, Tokyo or Barcelona is most like yours? In 90% of 720 searches, the closest match stayed in the top three in at least 8 of 10 robustness tests, but only 44% kept first place that consistently, so the study recommends showing a shortlist rather than a single "twin".
- **[NYC scores vs. outside sources](#sanity-check-against-outside-sources):** with equal weights, the ZIP scores have a rank correlation of 0.50 with home prices and mostly line up with an outside neighborhood ranking.

| | Factor | Metric | Source |
|---|---|---|---|
| **T** | Street trees | living street trees within 200 m of the average home | NYC Parks' [tree inventory](https://data.cityofnewyork.us/d/hn5i-inap) and [planting spaces](https://data.cityofnewyork.us/d/82zj-84is), [Housing Database](https://data.cityofnewyork.us/d/8zyi-kxay) |
| **D** | Dogs | dog licenses per 1,000 residents, active on the last issue date in the newest extract (Dec 31, 2025) | [NYC Dog Licensing](https://data.cityofnewyork.us/d/nu7n-tubp) |
| **F** | Restaurants | restaurants on the Health Department's active list within 800 m (about a 10-minute walk) of the average home | [DOHMH Restaurant Inspections](https://data.cityofnewyork.us/d/43nn-pn8j), [Housing Database](https://data.cityofnewyork.us/d/8zyi-kxay) |
| **Q** | Quiet | *fewer* distinct addresses with 311 noise complaints per 1,000 residents (last 12 months) | [311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9) |
| **R** | No rats | *fewer* distinct addresses with 311 rodent complaints per 1,000 residents (last 12 months) | [311 Service Requests](https://data.cityofnewyork.us/d/erm2-nwe9) |
| **P** | Parks | *more* acres of parkland within 800 m of the average home (default), or *shorter* distance to the nearest park, playground or garden of any size, which you pick on the page | [Parks Properties](https://data.cityofnewyork.us/d/enfh-gkve), [Housing Database](https://data.cityofnewyork.us/d/8zyi-kxay) |
| **C** | Low crime | *fewer* reported felonies (trailing 12 months) per 1,000 daytime population, per 1,000 residents, or per km², which you pick on the page | [NYPD Complaints, current](https://data.cityofnewyork.us/d/5uac-w243) + [historic](https://data.cityofnewyork.us/d/qgea-i56i); [Census LODES](https://lehd.ces.census.gov/data/#lodes) for jobs |
| **S** | Subway | *shorter* distance from the average home to a subway or Staten Island Railway station | [MTA Subway Stations](https://data.ny.gov/d/39hk-dx4f), [Housing Database](https://data.cityofnewyork.us/d/8zyi-kxay) |

Boundaries come from [Modified ZIP Code Tabulation Areas (MODZCTA)](https://data.cityofnewyork.us/d/pri4-ifjk). Population is the Census Bureau's [2020–2024 American Community Survey](https://www.census.gov/programs-surveys/acs/data/summary-file.html) (table B01003), the newest five-year release. Each ZIP is labeled with the neighborhood that held the most street trees there in the [2015 Street Tree Census](https://data.cityofnewyork.us/d/uvpi-gqnh), which is now used only for these names. Roosevelt Island (10044) is named separately because the tree census missed it.

## Finding a neighborhood

In **ZIP rankings** you can search by neighborhood or ZIP, filter to a borough, and sort the list by your overall score, by any single factor, or by name, best or worst first. The map dims ZIPs that don't match and zooms to the ones that do.

Search matches a ZIP's main neighborhood name, every neighborhood holding at least 10% of its street trees, and a short list of everyday names the official labels miss, such as Hell's Kitchen, Bed-Stuy, FiDi and LIC (`AKA` and `ZIP_AKA` in `pipeline/build.py`).

## Neighborhood twins

Which part of Manhattan feels most like Park Slope? Choose **Neighborhood twins** or click a ZIP and select **Find neighborhood twins** on its card. The starting ZIP is A. B is its closest match in another borough. Use the borough menu to narrow the search or include the whole city. Browse matches with the arrows, pick one from the B menu, or click any ZIP on the map to compare it with A. Clicking outside the current scope widens the search to All NYC.

Try **11215** with Balanced weights and the default measures (Acres nearby and Daytime pop.). In the checked-in data its best cross-borough match is **10024** on the Upper West Side, at **90%**. Both have about 19 dog licenses per thousand residents, yet the average home has 48.6 acres of parkland nearby in 11215 and 121 in 10024.

The map ranks eligible ZIPs by similarity to A. The dots compare citywide percentiles, with higher values on the right, and the numbers show the original measurements. The match percentage is 100 minus the weighted mean of the absolute percentile gaps across factors. Two ZIPs with the same overall happiness score can have very different profiles. A high match can also reflect shared drawbacks.

- Only factors measured for both ZIPs count. Together they must cover at least half your chosen weight. All-zero weights give no matches.
- Changing a slider, preset or measurement finds the best match again. **Swap ZIPs** keeps the pair and shows the reverse ranking.
- **Copy link** captures both ZIPs, the search scope, weights and measures in the URL fragment. Opening it leaves saved preferences alone. Results may change after a data refresh; if B is no longer in the linked scope, the search widens to All NYC.

Run the scoring, search, matching and link tests with `node --test tests/*.test.mjs` (Node 18+), and the pipeline's geometry and counting tests with `python3 -m unittest discover -s tests -p "test_*.py"` (standard library only). The Python tests check the grid fill, nearest-distance transform, disk counts and park-acre totals against brute-force versions on small synthetic maps, plus the street tree, population, dog license and 311 address counts. GitHub Actions runs both, and compiles the pipeline, on pushes to `main` and on pull requests.

## How the score works

Each factor becomes a **percentile rank** across the city's ZIPs, so 90 means "better than 90% of ZIPs" (Quiet and No rats are flipped, so fewer complaints rank higher). Your score is the weighted average of those percentiles using your slider weights. The map colors ZIPs by where that score ranks, in seven bands.

Percentiles keep any single factor's outliers from dominating. That matters most for noise: one Bronx address logged about 33,000 noise complaints in the 12 months the data covers. For that reason the noise metric counts *distinct incident addresses* rather than total complaints. 311 pads some street names with extra spaces, so "69 WEST   68 STREET" and "69 WEST 68 STREET" count as one address.

### Crime

The NYPD publishes complaints in two datasets: the current year to date, updated quarterly, and a historic file covering earlier years. The pipeline takes the latest report date in the current dataset and pulls the 12 months through that date from both files. The API groups felony and misdemeanor complaints by location, and each location goes to the ZIP containing it on the same 50 m grid used for parks. A point that geocodes into a gap between ZIP polygons, which often happens on boundary streets, goes to the nearest ZIP within 200 m. Felonies drive the score; misdemeanors appear on each ZIP's card when you choose Residents or Per km².

Crime has three measures, chosen with a toggle under the Low crime slider:

- **Daytime population** (default): felonies per 1,000 people who are in the ZIP during the workday. That is residents, minus residents who commute out to a job, plus everyone whose job is in the ZIP, the same approach as the Census Bureau's commuter-adjusted population. Job counts come from the Census Bureau's [LODES](https://lehd.ces.census.gov/data/#lodes) 2024 data (version 8.5): primary jobs by workplace (WAC) and by home (RAC), placed into ZIPs by census-block location. Citywide this gives 9.3 million people by day against 8.5 million residents.
- **Residents:** felonies per 1,000 residents. Business districts score worst because their crime is divided among few residents. Midtown's 10018 has 149 felonies per 1,000 residents but only 9 per 1,000 daytime population.
- **Per km²:** felonies per square kilometer, however many people are there.

### Measuring from homes: trees, restaurants, parks and subway

These four factors are measured from where people live, not across a ZIP's whole area. An earlier version averaged over all land, so power plants, rail yards and industrial waterfront counted as much as apartment blocks.

- **Homes:** 2020 Census housing units by census block plus net units completed since, from City Planning's [Housing Database](https://data.cityofnewyork.us/d/8zyi-kxay): 3.8 million units, each block placed at its Census internal point. City tax-lot data (PLUTO) agrees ZIP by ZIP (r = 0.990), but it roughly doubles the units at large complexes such as Roosevelt Island and Starrett City.
- **Street trees:** every living street tree within 200 m of the home, about your block and the next ones over. Trees come from the inventory NYC Parks works from, which it updates as it plants, inspects and removes them. Stumps, dead trees and trees inside parks are left out.
- **Restaurants:** every restaurant on the Health Department's active list within 800 m, about a 10-minute walk. About 13% of them have applied for a permit but haven't been inspected yet, so some may not be open. About 3% of restaurants have no coordinates, mostly airport terminals and new permits; they're left out.
- **Parks**, two measures chosen with a toggle under the slider:
  - **Acres nearby** (default): acres of parkland within 800 m (about a 10-minute walk) of the home, so a big park counts for more than a pocket playground. Each 50 m cell carries the share of it that is park, measured on a 10 m sub-grid.
  - **Nearest park:** straight-line distance to the nearest park edge (zero inside a park).

  Any park, playground, ballfield, nature area, beach, waterfront park, historic house park or garden counts, whatever its size. Parkway margins, traffic triangles, medians and lots don't. The two measures can disagree. Central Astoria (11103) has a small playground within about 330 m of the typical home, but only 3.9 acres of park within 800 m, because Astoria Park is about 1.5 km away. Flatbush is the reverse: far from small parks but within reach of Prospect Park.
- **Subway:** straight-line distance from the home to the nearest subway or Staten Island Railway station.

`pipeline/access.py` draws the city on a 50 m grid. Distances use a vector-propagation distance transform: every cell learns the location of its nearest park edge (sampled every 20 m) or station, and each home's distance is measured from its own location to that point. Counts sum the trees or restaurants in a disk of cells around each home. Searches run citywide, so a park or restaurant just over a ZIP line counts for the neighbors. That matters because ZIP boundaries usually leave out big parks; Prospect Park sits outside the Park Slope ZIP.

Each ZIP's figure is the average over its homes, weighted by units. The card also shows the share of homes within 800 m of a station. Choose **Nearest park** to see the share within 400 m of a park (about a 5-minute walk).

### How sure are these numbers?

`python3 pipeline/validate.py` re-checks the inputs and the math after each build:

- **Totals:** 711,426 living street trees, 97% of restaurants and 3.8 million housing units have coordinates. ZIP populations add up to 8.48 million, matching the city total in the same survey to within 0.01%.
- **Placement:** ZIPs assigned from coordinates agree with the address ZIPs in the tree and restaurant data (r = 0.997 and 0.995), and housing units agree with a second source, PLUTO (r = 0.990).
- **Grid math:** for 300 randomly sampled residential blocks, the grid's distances match an exact search over the raw park outlines and station points to within 2 m typically (20 m for 90% of blocks). Tree and restaurant counts are typically within 3% and 0.5% of exact counts from the grid cell center. Total park area on the grid is within 1.1% of the listed acreage. For 40 of those blocks, the pipeline also checks park acres within 800 m against a 10 m grid. The median difference is 0.2 acres (1.3%), and 90% are within 1.5 acres.

The scores depend more on choices about how to measure, and some sources carry known biases.

| Factor | Data | Main uncertainty |
|---|---|---|
| Restaurants | Active list only, but about 13% are new permits not yet inspected | The 800 m radius; counts every kind of food service equally |
| Subway | Exact station locations | Straight-line, not walking routes or service frequency |
| Parks | Park area on the grid is within 1.1% of listed acreage | Which measure you pick: acres nearby and nearest park often rank a ZIP differently. NYC Parks land only, so federal parkland (Jacob Riis, Floyd Bennett Field) and private spaces don't count |
| Low crime | Totals reconcile to the source within 0.05% | The denominator (residents, daytime population or km²) changes rankings more than anything else; reporting and enforcement patterns |
| Street trees | Parks' working inventory, updated every two weeks | Not a fresh survey: about three-quarters of the records date from 2015–2016, and a tree that died since counts until Parks records it |
| Quiet, No rats | Complete 311 records | Measures who calls 311, not only noise or rats; one building can generate tens of thousands of calls |
| Dogs | Licensed dogs only | Licensing is far from universal, and compliance likely varies by neighborhood |

Population figures (2020–2024 ACS) are survey averages over five years with their own margins of error, especially in small ZIPs. Cards for ZIPs under 10,000 residents say so. Fast-growing ZIPs may still be undercounted: Lower Manhattan's 10004 shows slightly more homes (3,840) than residents (3,711), and its card says so. Two other ZIPs need care because the Census draws their outlines differently from the map: the Upper West Side's 10069 and Starrett City's 11239. A block-by-block estimate puts about 10,200 people inside the map's 10069, not 6,500, and about 11,700 inside 11239, not 16,400. The neighboring 10023 and 11208 absorb the difference: 10023 is probably about 5,500 people too high and 11208 about 4,600 too low.

Three census areas cross the city line: 11001 and 11040, mostly in Nassau County, and 10470, which reaches slightly into Westchester. Only their city residents are counted, estimated by splitting each city block group's population across its blocks by housing units.

### Sanity check against outside sources

With every slider at 5, the scores were compared with what people pay to live in each ZIP, with an outside ranking, and with well-known facts for each factor.

**Home prices.** A price index per ZIP was built from the Department of Finance's [2024–2025 sales](https://data.cityofnewyork.us/d/w2pb-icbu): each housing type's median compared with the citywide median for that type. Bulk portfolio sales, where every unit carries the whole deal's price, were dropped. Sales under $100,000 were left out too. The score's rank correlation with price is **0.50**. Prices also reflect schools, commute and housing type, which the score doesn't measure. Dogs (0.60), restaurants (0.55) and low crime (0.48) track price most closely, then subway (0.37) and street trees (0.33). Three factors run slightly against it: Quiet (−0.23), No rats (−0.23) and Parks (−0.13). I don't know why. One possibility for the first two is that people in pricier areas call 311 more; a [Pacific Standard analysis](https://psmag.com/social-justice/gentrification-increaes-noise-complaints-in-nyc/) of 41 census tracts, not peer reviewed, found calls rising faster in gentrifying ones, though that's about growth, not price. `python3 pipeline/price_check.py` rebuilds the index and prints these figures.

**Outside ranking.** Neighborhoods that [Niche](https://www.niche.com/places-to-live/search/best-neighborhoods/m/new-york-city-metro-area/) ranks highly mostly land high here: the Upper West Side #6–9 (10023–10025), Brooklyn Heights #15, Kips Bay #19, Park Slope #21, Forest Hills #23, Chelsea #27. The clear misses are Riverdale and Spuyten Duyvil (#105 and #94 here), which Niche ranks first for buying a house. Niche weighs schools, housing and cost, and Riverdale's greenery is mostly private estates, parkland and private streets that a count of city street trees doesn't include.

**Per factor.**
- **Crime:** Brownsville, East New York, Mott Haven, Mount Hope and Melrose have some of the highest felony rates per 1,000 people by day. Brownsville's shooting rate is [nearly four times the city's](https://www.thetrace.org/2025/10/brownsville-ny-gun-violence-prevention/).
- **Rats:** the five ZIPs with the highest rates are Central Harlem (10030), Bed-Stuy (11216), Ocean Hill (11233), 10004 at the tip of Manhattan and Clinton Hill–Prospect Heights (11238). Harlem, Bed-Stuy and Prospect Heights are in the city's [rat mitigation zones](https://a816-dohbesp.nyc.gov/IndicatorPublic/data-features/rat-report/). 10004 isn't. Its rate rests on 17 addresses and 3,711 residents, so it swings easily.
- **Trees:** Hunts Point ranks second. That's real: it was a MillionTreesNYC [Trees for Public Health](https://web.mit.edu/nature/projects_14/pdfs/2014-NYCMillionTrees-Debats.pdf) priority area, and its housing sits in a small, densely planted core.
- **Subway, restaurants, parks:** eastern Queens and Staten Island have the worst subway access, Midtown and the East Village the most restaurants, and the Rockaway beaches and Upper West Side the most parkland.

**What the check fixed.**
- **Rats:** one Astoria building logged 447 rodent calls, 70% of its ZIP's total. Rats now count addresses with complaints, as Quiet already did.
- **Tree gaps:** Roosevelt Island (streets run by RIOC) and Breezy Point (private co-op streets) showed almost no trees because NYC Parks doesn't manage their streets. They now show "not covered", and the score uses their other factors.
- **Roosevelt Island:** now has a name.

**What remains.**
- **Self-managed communities score best on complaints.** Roosevelt Island, Battery Park City's 10282, Co-op City and Breezy Point have four of the city's six lowest rates of addresses with 311 rodent complaints, and four of its six lowest for noise. Each has its own management handling maintenance, so some problems may never reach 311.
- **ZIPs blend neighborhoods.** 11231 mixes Carroll Gardens with Red Hook, 10013 mixes Tribeca with SoHo and Chinatown, and 11101 mixes Long Island City's towers with the Sunnyside rail yards.
- **Equal weights favor dense, walkable areas.** Manhattan ZIPs average 63 against 43–49 in the other boroughs. Suburban-style neighborhoods do better with the Nature first or Safety first presets.
- **Rodent inspections don't fix rats.** The Health Department's [inspection data](https://data.cityofnewyork.us/d/p937-wjvj) seemed promising, but its hit rate depends on how inspectors work in each area. In rat mitigation zones they sweep whole blocks, while elsewhere they follow complaints, so the rate can't be compared across ZIPs.

## Six-city experiment

[Elsewhere](docs/six-cities/index.html) compares 144 locations in New York, London, Paris, Berlin, Tokyo and Barcelona. Explore three matches at a time and see how the rankings respond to moving the center or changing the radius. The sample uses a separate model and leaves the NYC ZIP scores unchanged.

Serve `docs/` as described below and open [the study](http://localhost:8000/six-cities/). The [methods and reproduction guide](studies/six-cities/README.md) covers the 30 reviewed pairs and all 720 searches.

## Run it

From the repository root, serve the checked-in data and open [the map](http://localhost:8000/). The NYC map loads d3 from cdnjs, so it needs internet access.

```sh
python3 -m http.server -d docs 8000
```

To replace the checked-in NYC data with a fresh build, run these from the repository root:

```sh
python3 pipeline/build.py            # fetch + aggregate -> docs/data/mappiness.geojson
python3 pipeline/validate.py         # re-check totals, placement and grid math
```

The NYC pipeline uses only the Python standard library. Most aggregation happens server-side via SoQL `GROUP BY` queries. The largest downloads are the tree inventory (about 200 MB in two files) and the Census files (about 35 MB). The first run takes a few minutes, mostly the 311 queries; cached reruns take about 15 seconds. API responses are cached in `pipeline/.cache/`; use `python3 pipeline/build.py --refresh` to refetch. A build that reuses cached files records the oldest download date in the data's metadata, and the page shows it. The 12-month 311 window ends just before the first of this month by default. Pass `--end YYYY-MM-DD` to the build script to choose a different cutoff. Set `SOCRATA_APP_TOKEN` to avoid throttling.

**What's in the checked-in data.** Built on December 23, 2026 from fresh downloads. Each source is the newest release available that day:

| Source | Covers |
|---|---|
| 311 complaints | December 1, 2025 through November 30, 2026 |
| Felonies and misdemeanors | October 1, 2025 through September 30, 2026 |
| Street trees | inventory updated December 10, 2026 (planting spaces, October 22, 2026) |
| Dog licenses | active on December 31, 2025, the last issue date in the 2026 extract |
| Restaurants | list updated December 22, 2026 |
| Population | 2020–2024 American Community Survey |
| Jobs | 2024 (LODES 8.5) |
| Housing | 2020 Census plus completions, updated September 30, 2026 |

`pipeline/refresh_counts.py` recounts only the dog licenses and 311 addresses in an existing file, for when a full build isn't wanted.

`docs/` is a static site with no build step. The live copy is served by GitHub Pages from `/docs` on `main`.

## Caveats

- Daytime population counts commuters but not tourists, shoppers or nightlife crowds, so Times Square, SoHo and similar areas still look worse than they would with a true visitor count. LODES leaves out self-employed workers, and residents (2020–2024) and jobs (2024) cover different periods. Complaint data also reflects reporting and enforcement patterns, not only what happened.
- Park and subway distances are straight lines. Real walks are longer, especially where highways, rail yards or water get in the way.
- Parks cover NYC Parks property only. Federal parkland in Gateway National Recreation Area, such as Jacob Riis Park and Floyd Bennett Field, isn't in the dataset, so the western Rockaways score lower than a visitor might expect.
- The last complete walk-every-block count of street trees was the 2015 census. The map uses Parks' inventory instead, which started from that census and has been updated since. The city's next census, [Trees Count 2025](https://www.nycgovparks.org/reg/trees-count), is under way, but its street-tree results aren't published yet.
- Dog licenses undercount dogs, since many owners never license them. Treat the dog metric as relative, not as a dog census.
- 311 measures complaints, not conditions. Neighborhoods differ in how readily residents call 311.
- The city's data has no rodent complaints filed through the 311 mobile app from September 17, 2025 through July 27, 2026, about eight months of the 12 counted here. The app made up about a third of rodent complaints in summer 2025. Rat rates are therefore lower than they should be, more so in ZIPs where people favor the app.
- Population is a 2020–2024 average, not a count of who lives there today.

## License

The code is under the [MIT License](LICENSE). The NYC data in `docs/data/` comes from [NYC Open Data](https://opendata.cityofnewyork.us/), [data.ny.gov](https://data.ny.gov/) and the U.S. Census Bureau and stays under those sources' terms. The six-city study's map data is © OpenStreetMap contributors under ODbL 1.0, with full attribution in [its README](studies/six-cities/README.md); its fonts keep their own licenses.
