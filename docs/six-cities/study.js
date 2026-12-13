async function loadStudy() {
  const response = await fetch("./study.json");
  if (!response.ok)
    throw new Error("Study data returned HTTP " + response.status);
  const { profiles: db, runs } = await response.json();
  const cases = runs.filter((x) => x.review),
    cities = [...new Set(runs.map((x) => x.source))];
  const $ = (id) => document.getElementById(id),
    pretty = (s) => (s === "NewYork" ? "New York" : s);
  let current;
  $("orig").innerHTML = cities
    .map(
      (c) =>
        '<optgroup label="' +
        pretty(c) +
        '">' +
        Object.keys(db)
          .filter((k) => db[k].city === c)
          .map((k) => '<option value="' + k + '">' + db[k].name + "</option>")
          .join("") +
        "</optgroup>",
    )
    .join("");
  const fields = {
    food: "Food spots",
    cafe: "Cafés & bakeries",
    bars: "Bars & pubs",
    retail: "Shops",
    culture: "Cultural venues",
    rail: "Nearest rail",
    green: "Green cover",
    water: "Nearest water",
    relief: "Local relief",
    built: "Building cover",
    streets: "Streets (km/km²)",
    grid: "Grid alignment",
  };
  function display(o, k) {
    let v = o[k];
    if (["rail", "water", "relief"].includes(k))
      return (
        (v === 1500 ? "≥" : "") + Math.round(v).toLocaleString("en") + " m"
      );
    if (["green", "built", "grid"].includes(k)) return v.toFixed(1) + "%";
    if (k === "streets") return v.toFixed(1);
    return v.toLocaleString("en");
  }
  function show(r, n = 0) {
    current = r;
    const a = db[r.source_id],
      ids = [r.first_id, r.second_id, r.third_id],
      b = db[ids[n]],
      idx = cases.indexOf(r);
    $("orig").value = r.source_id;
    $("dest").innerHTML = cities
      .filter((c) => c !== a.city)
      .map((c) => '<option value="' + c + '">' + pretty(c) + "</option>")
      .join("");
    $("dest").value = r.target;
    $("maps").innerHTML = [a, b]
      .map(
        (p) =>
          "<div><small>" +
          pretty(p.city) +
          "</small><h3>" +
          p.name +
          '</h3><div class="tile" role="img" aria-label="Street map of ' +
          p.name +
          '" style="background-image:url(maps/' +
          p.city +
          ".png);background-position:" +
          (p.tile % 6) * 20 +
          "% " +
          (Math.floor(p.tile / 6) * 100) / 3 +
          '%"></div></div>',
      )
      .join("");
    $("tabs").innerHTML = ids
      .map(
        (id, i) =>
          '<button aria-pressed="' +
          (n === i) +
          '" data-index="' +
          i +
          '">' +
          (i + 1) +
          " · " +
          db[id].name +
          "</button>",
      )
      .join("");
    $("case").textContent = n
      ? "Alternative " + (n + 1) + " of 3"
      : idx >= 0
        ? "Field note " + (idx + 1) + " / 30"
        : "Closest of 24 candidates";
    $("note").textContent = n
      ? "Compare the measurements for " +
        b.name +
        " with " +
        a.name +
        ". The original winner was " +
        r.first +
        "."
      : r.notes ||
        "The biggest contribution to the distance comes from " +
          fields[r.largest_gap].toLowerCase() +
          " (" +
          display(a, r.largest_gap) +
          " vs " +
          display(b, r.largest_gap) +
          "). " +
          r.second +
          " is the runner-up.";
    $("metrics").innerHTML =
      "<thead><tr><th>Measure</th><th>" +
      a.name +
      "</th><th>" +
      b.name +
      "</th></tr></thead><tbody>" +
      Object.entries(fields)
        .map(
          ([k, l]) =>
            "<tr><td>" +
            l +
            "</td><td>" +
            display(a, k) +
            "</td><td>" +
            display(b, k) +
            "</td></tr>",
        )
        .join("") +
      "</tbody>";
    const tests = [
      "450 m radius",
      "800 m radius",
      "Move north",
      "Move south",
      "Move east",
      "Move west",
      "Double amenities",
      "Double geography",
      "Double urban form",
      "Remove relief",
    ];
    const ranks = [
      "small",
      "large",
      "north",
      "south",
      "east",
      "west",
      "amenities2",
      "geography2",
      "form2",
      "noRelief",
    ].map((key) => r[key + "_rank"]);
    $("check").innerHTML = n
      ? ""
      : '<div id="stability">Held first place in ' +
        r.wins +
        ' of 10 tests</div><div class="segments">' +
        ranks
          .map(
            (v, i) =>
              '<i title="' +
              tests[i] +
              " · #" +
              v +
              '" style="background:' +
              (v === 1 ? "#204ad6" : v <= 3 ? "#95acef" : "#d8dcdf") +
              '"></i>',
          )
          .join("") +
        '</div><div class="sub">First in ' +
        r.wins +
        " · Second or third in " +
        (r.top3 - r.wins) +
        " · Outside the top three in " +
        (10 - r.top3) +
        "</div><details><summary>See all tests and the gap to second</summary><table>" +
        ranks
          .map(
            (v, i) => "<tr><td>" + tests[i] + "</td><td>#" + v + "</td></tr>",
          )
          .join("") +
        '</table><p class="sub">Model distance to ' +
        r.first +
        " is " +
        r.distance.toFixed(3) +
        " and to " +
        r.second +
        " is " +
        (r.distance + r.gap).toFixed(3) +
        ". Lower is closer. Across all 720 searches the median winning distance is 0.825.</p></details>";
    $("lenses").innerHTML = [
      ["Amenities only", r.amenities],
      ["Geography only", r.geography],
      ["Urban form only", r.form],
      ["City-relative", r.relative],
    ]
      .map(([l, v]) => "<div><small>" + l + "</small><b>" + v + "</b></div>")
      .join("");
  }
  $("tabs").onclick = (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    const n = Number(button.dataset.index);
    show(current, n);
    $("tabs").children[n].focus({ preventScroll: true });
  };
  $("orig").onchange = () => {
    let options = runs.filter((x) => x.source_id === $("orig").value);
    show(
      options.find((x) => x.target === current.target) ||
        options.find((x) => x.review) ||
        options[0],
    );
  };
  $("dest").onchange = () =>
    show(
      runs.find(
        (x) =>
          x.source_id === current.source_id && x.target === $("dest").value,
      ),
    );
  $("prev").onclick = () =>
    show(
      cases[
        ((cases.indexOf(current) < 0 ? 0 : cases.indexOf(current)) +
          cases.length -
          1) %
          cases.length
      ],
    );
  $("next").onclick = () =>
    show(cases[(cases.indexOf(current) + 1) % cases.length]);
  show(cases[0]);
  document.getElementById("status").hidden = true;
  document.querySelector(".box").hidden = false;
}
loadStudy().catch((error) => {
  console.error(error);
  document.getElementById("status").textContent =
    "Unable to load the comparison data. Reload the page to try again.";
});
