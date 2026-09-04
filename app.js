// Mappiness: a small Leaflet choropleth over US Census-derived state data.
// Data flow: data/us-states.geojson (boundaries) joined by state name against
// data/state_data.json (metric values), which scripts/build_data.py produces
// from the vendored raw CSVs in data/.

const map = L.map("map", { scrollWheelZoom: true }).setView([37.8, -96], 4);

let geoLayer = null;
let statesByName = null;
let currentMetric = METRICS[0];

const select = document.getElementById("metric-select");
for (const metric of METRICS) {
  const opt = document.createElement("option");
  opt.value = metric.key;
  opt.textContent = metric.label;
  select.appendChild(opt);
}
select.value = currentMetric.key;
select.addEventListener("change", () => {
  currentMetric = METRICS.find((m) => m.key === select.value);
  render();
});

Promise.all([
  fetch("data/us-states.geojson").then((r) => r.json()),
  fetch("data/state_data.json").then((r) => r.json()),
]).then(([geojson, stateData]) => {
  statesByName = new Map(stateData.map((d) => [d.name, d]));
  geoLayer = L.geoJSON(geojson, {
    style: styleFeature,
    onEachFeature: attachInteractions,
  }).addTo(map);
  map.fitBounds(geoLayer.getBounds());
  render();
});

// Quantile breaks (5 breakpoints -> 6 buckets) over whatever states have a
// value for the current metric. Recomputed on every metric switch since
// each metric has its own distribution.
function computeBreaks(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const breaks = [];
  for (let i = 1; i < 6; i++) {
    const idx = Math.floor((sorted.length * i) / 6);
    breaks.push(sorted[Math.min(idx, sorted.length - 1)]);
  }
  return breaks;
}

function colorFor(value, breaks, scale) {
  if (value === undefined || value === null) return "#e0e0e0"; // no data
  for (let i = 0; i < breaks.length; i++) {
    if (value <= breaks[i]) return scale[i];
  }
  return scale[scale.length - 1];
}

let currentBreaks = [];

function styleFeature(feature) {
  const entry = statesByName.get(feature.properties.name);
  const value = entry ? entry[currentMetric.key] : undefined;
  return {
    fillColor: colorFor(value, currentBreaks, currentMetric.scale),
    weight: 1,
    color: "#666",
    fillOpacity: 0.85,
  };
}

function attachInteractions(feature, layer) {
  layer.on({
    mouseover: (e) => {
      e.target.setStyle({ weight: 2.5, color: "#222" });
      e.target.bringToFront();
    },
    mouseout: (e) => geoLayer.resetStyle(e.target),
  });

  const entry = statesByName ? statesByName.get(feature.properties.name) : null;
  layer.bindTooltip("", { sticky: true });
  layer.on("tooltipopen", () => {
    const value = entry ? entry[currentMetric.key] : undefined;
    const text =
      value === undefined
        ? `<strong>${feature.properties.name}</strong><br>No data`
        : `<strong>${feature.properties.name}</strong><br>${currentMetric.label}: ${currentMetric.format(value)}`;
    layer.setTooltipContent(text);
  });
}

function render() {
  const values = [...statesByName.values()]
    .map((d) => d[currentMetric.key])
    .filter((v) => v !== undefined && v !== null);
  currentBreaks = computeBreaks(values);

  geoLayer.setStyle(styleFeature);
  document.getElementById("metric-vintage").textContent = `(${currentMetric.vintage})`;
  renderLegend(values);
}

function renderLegend(values) {
  const legend = document.getElementById("legend");
  legend.innerHTML = "";

  const min = Math.min(...values);
  const bounds = [min, ...currentBreaks];

  for (let i = 0; i < currentMetric.scale.length; i++) {
    const row = document.createElement("div");
    row.className = "legend-row";

    const swatch = document.createElement("span");
    swatch.className = "legend-swatch";
    swatch.style.backgroundColor = currentMetric.scale[i];

    const label = document.createElement("span");
    const lower = currentMetric.format(Math.round(bounds[i]));
    const upper =
      i < currentBreaks.length ? currentMetric.format(Math.round(currentBreaks[i])) : null;
    label.textContent = upper ? `${lower} – ${upper}` : `${lower}+`;

    row.appendChild(swatch);
    row.appendChild(label);
    legend.appendChild(row);
  }

  const noData = document.createElement("div");
  noData.className = "legend-row";
  const swatch = document.createElement("span");
  swatch.className = "legend-swatch";
  swatch.style.backgroundColor = "#e0e0e0";
  const label = document.createElement("span");
  label.textContent = "No data";
  noData.appendChild(swatch);
  noData.appendChild(label);
  legend.appendChild(noData);
}
