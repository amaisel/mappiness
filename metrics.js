// Metric registry. Add a new metric by adding an entry here and a matching
// field in data/state_data.json (see scripts/build_data.py) -- app.js reads
// this list to populate the dropdown, so nothing else needs to change.
const METRICS = [
  {
    key: "population",
    label: "Population",
    vintage: "2014 estimate",
    format: (v) => v.toLocaleString(),
    // Sequential blues, light -> dark (colorbrewer "Blues", 6-class).
    scale: ["#eff3ff", "#c6dbef", "#9ecae1", "#6baed6", "#3182bd", "#08519c"],
  },
  {
    key: "median_income",
    label: "Median household income",
    vintage: "2015, ACS 5-year estimate",
    format: (v) => `$${v.toLocaleString()}`,
    // Sequential greens, light -> dark (colorbrewer "Greens", 6-class).
    scale: ["#edf8e9", "#c7e9c0", "#a1d99b", "#74c476", "#31a354", "#006d2c"],
  },
];
