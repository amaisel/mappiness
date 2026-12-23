# Elsewhere • Six-city feasibility study

**Where else feels like here?** If you love Williamsburg, which part of Tokyo should you visit? This study tests whether open map data can answer that question well enough to put in front of people. It compares 144 neighborhoods in New York, London, Paris, Berlin, Tokyo and Barcelona, ranks the closest matches for each one in every other city, and then checks how much those rankings move when the setup changes.

**Short answer:** a shortlist of three holds up, a single "twin" does not. The closest match stays in the top three under most reasonable changes to the setup, but first place often flips. The study recommends showing three candidates and letting people choose what "similar" means to them.

To browse the results, run `python3 -m http.server -d docs 8000` from the repository root and open [the study page](http://localhost:8000/six-cities/). It works offline with the checked-in data.

## Findings

All numbers below come from the checked-in data and reproduce exactly with `rank.py` (see [Reproduction](#reproduction)).

1. **A shortlist is reliable, a single answer is not.** Each of the 720 searches was rerun under ten variations: a smaller or larger circle, the center moved 150 m in each direction, more weight on one group of measurements, and no elevation relief. In 645 searches (90%) the original winner stayed in the top three in at least 8 of the 10 tests. Only 315 (44%) kept first place that often, and 107 (15%) kept it in all ten.
2. **Circle size matters most.** Changing the radius from 600 m to 450 m or 800 m kept the same winner in 55% to 59% of searches. Moving the center 150 m kept it in 67% to 71%, dropping elevation relief in 62%, and doubling the weight on one group in 75% to 78%. Changing the radius moves the answer more than any other test.
3. **"Similar" depends on what you care about.** Ranking on amenities alone, geography alone or street form alone picks the same winner in all three only 11 times out of 720. A version that compares places by their rank within their own city (is this one of Paris's busier spots?) agrees with the main model on 190 of 720.
4. **A few places soak up the matches.** Nakano is the top Tokyo match for 15 of 24 New York points, and for 38 of the 120 searches into Tokyo. Limiting each destination to one use per city pair gives every point its own match, but raises the average distance by 22% and sends 315 searches outside their own top three. Allowing up to three uses costs 2.6% and moves only 14 searches out of the top three.
5. **Stable is not the same as close.** Barri Gòtic's match in Berlin, Neukölln, wins all ten tests, yet it is the most distant of the 30 reviewed pairs: Barri Gòtic has over three times the food spots and far denser streets. Every search has a winner by construction, so the page needs a way to say "nothing here is very close."
6. **No clear city "types."** Clustering the 144 places into three to eight groups gave weak separation (best silhouette score 0.16), so the study keeps neighborhood archetypes out of the results.
7. **Some cities sit closer together.** Averaging the median winning distance in both directions, Berlin and London are the closest pair (0.66) and Barcelona and Berlin the farthest apart (1.01). With 24 hand-picked points per city, treat this as a description of the sample, not of the cities.

### Reviewed pairs

Thirty searches, one for each direction between two cities, have written notes in `notes.json` that the page steps through. Some examples:

| From | To | Winner | Tests won (of 10) | Note |
|---|---|---|---|---|
| Upper West Side | Barcelona | El Poblenou | 10 | Closest reviewed pair: aligned grids, similar building cover, nearly identical café counts |
| Le Marais | New York | SoHo | 10 | Amenities and street form both pick SoHo |
| Canary Wharf | Tokyo | Tsukiji | 2 | Similar food and retail counts, but Canary Wharf has much lower street density |
| Barri Gòtic | Berlin | Neukölln | 10 | Stable but the most distant reviewed pair |

The notes check the model against its own measurements. They help explain results, but they are not independent validation.

### What would come next

The proposed next step is a test with people who know both cities: a blind choice between the three suggested places, a fourth plausible alternative and "none of these," compared against a simple venue-count baseline. That would show whether the model beats a cheap heuristic before adding more cities.

## How it works

- **Sample.** 24 hand-picked points per city (`anchors.csv`), mostly well-known central neighborhoods, each with a 600 m circle.
- **Measurements.** Twelve features from OpenStreetMap and Mapzen terrain tiles, in three groups that each get a third of the weight:
  - Amenities: counts of food, cafés, bars, shops and culture venues, plus distance to the nearest rail stop
  - Geography: green cover, distance to water and elevation relief
  - Urban form: building coverage, street length per area and how grid-like the streets are
- **Matching.** Venue counts, distances, green cover and relief are log-scaled, and every feature is standardized across all 144 places. Distance is a weighted Euclidean distance, lower is closer. Each place searches the 24 candidates in each of the other five cities, giving 720 searches.
- **Sensitivity tests.** Two radius changes (450 m and 800 m), four 150 m center shifts, three tests that double one group's weight, and one that drops relief. The exact definitions are under [Measurement details](#measurement-details).

## Limitations

- **No ground truth.** No residents rated any pair, and housing costs, population and demographics are not in the model. The sensitivity tests measure how stable the rankings are, not whether they are right. The tests are also correlated with each other, and nearby circles can overlap.
- **Small, central sample.** 24 points per city leaves out most neighborhoods, and each search always returns a winner even when every candidate is a poor fit.
- **Uneven map data.** OpenStreetMap tagging differs by city. Building heights are tagged for about 98% of sampled New York building observations but 18% in Tokyo, so height is left out. Tokyo's relief values are mostly whole meters, a sign of coarser terrain data there; relief carries one ninth of the weight.
- **Straight-line distances.** Distances to rail and water are straight lines, not walks.

## Files

- [profiles.csv](../../docs/six-cities/profiles.csv) contains the baseline measurements for all 144 locations.
- `data/*.csv` holds all seven sampled geometries per point (the base circle, two radii and four center shifts).
- Generated `.cache/rankings.csv` contains all 720 searches, the top three, the change in distance between first and second, the original winner's rank in ten sensitivity tests and assignment alternatives. cap1, cap2 and cap3 set limits on the number of times a destination may appear per city pair. rank1, rank2 and rank3 show the resulting matched place's position in the original independent ranking.
- Generated `.cache/review.csv` has the 30 reviewed pairs and their notes. The first five points in each city rotate through destinations according to the offsets in rank.py.
- The ranking script prints data diagnostics, cluster tests, assignment results and summary statistics. `docs/six-cities/maps/` contains same-scale thumbnail maps, with venue dots for the measured 600 m circle. They were redrawn after a drawing fix from the same 2026-12-12 extracts that were measured (checksums match `sources.sha256`). Image corners outside the circle are excluded from the baseline measurement.
- `notes.json` and the findings narrative in `docs/six-cities/index.html` describe this particular data snapshot. Recheck both, and this README, if you replace the data.

## Reproduction

Run commands from this directory. Ranking uses the supplied CSVs and `notes.json`. You can skip geographic extraction. Python 3.12, pandas 2.2.3, numpy 2.3.5, scipy 1.17.0 and scikit-learn 1.8.0 were used. For the optional geographic extraction install osmium 4.4.0, shapely 2.2.0 and Pillow as well.

    python -m pip install -r requirements-rank.txt
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python rank.py
    python -m unittest test_rank.py -v

This regenerates `study.json` and `profiles.csv` in `docs/six-cities/`. The reproduction test rebuilds both files in a temporary directory, requires byte-for-byte equality with the published outputs, repeats after shuffling one city's rows, and checks that invalid profile keys and zero-variance features fail before publication. CI runs these tests without fetching any geographic data. If a reviewed match changes, update the notes for that pair before publishing.

For optional geographic extraction, run the following from this directory before ranking. This will replace the supplied measurements and map sheets. Download URLs track the latest snapshots and may differ from `sources.sha256`. The Python scripts read intermediate pickle files generated by extract.py. Use only files from your own run.

    mkdir -p .cache
    python terrain.py
    for city in NewYork London Paris Berlin Tokyo Barcelona
    do
        curl -fL "https://download.bbbike.org/osm/bbbike/$city/$city.osm.pbf" -o ".cache/$city.pbf"
        python extract.py "$city"
        python measure.py "$city"
    done

## Measurement details

The matched groups have equal aggregate weight. Features within each group split its weight equally. Square root of weighted squared standardized differences is reported as distance. All features except building coverage, street length density and grid alignment undergo log1p transformation. The two radius changes refit the scale to that radius's 144 samples. Origin shifts retain the base scale. For the separate relative model the same distance uses within-city ranks. Ties in candidate order follow the anchor order, independent of the order of measurement rows. Profile and variant keys must cover every anchor exactly once per variant; identity mismatches and unusable feature scales are rejected.

600 m circles are centered on approximate reference points. Source city shifts use 150 m north, south, east and west independently. Nearby circles can overlap. Amenity counts pool nodes and area representative points. Named duplicates within 25 m in a category are collapsed. Culture includes only selected tags and rail distance includes mapped subway entrances. Physical cover uses an 8 m lattice, and street segments use length-weighted subintervals of at most 10 m. Grid alignment equals 100 times the magnitude of the length-weighted mean of exp(4iθ) across bearings. Water uses coastline or water polygons of at least one hectare, capped at 1.5 km. Streams tagged only as lines are missed. Elevation relief uses the 90th minus 10th percentile of zoom 12 Terrarium tile elevations sampled every 35 m. Surface artifacts and tagging conventions can influence results. Height coverage counts mapped buildings with height or level tags over building observations intersecting the baseline 600 m circles and can count the same building in different samples. It does not measure the completeness of building footprints. Neither population density nor residential and commercial mix is estimated.

## Credits

Map data and adapted database © OpenStreetMap contributors, https://www.openstreetmap.org/copyright, available under ODbL 1.0 at https://opendatacommons.org/licenses/odbl/1-0/. PBF extract timestamps are 2026-12-12 UTC via https://download.bbbike.org/osm/bbbike/. Mapzen Terrain Tiles via AWS at https://registry.opendata.aws/terrain-tiles/ with attribution details at https://github.com/tilezen/joerd/blob/master/docs/attribution.md. DM Sans and Newsreader licenses are included in `docs/six-cities/fonts/`.
