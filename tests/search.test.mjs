import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { search } from "../docs/search.mjs";

const { features } = JSON.parse(readFileSync(new URL("../docs/data/mappiness.geojson", import.meta.url)));
const zips = query => [...search(features, query)].map(d => d.properties.zip);

test("a full neighborhood name finds only ZIPs with that name", () => {
  assert.deepEqual(zips("Brooklyn Heights"), ["11201"]);
  assert.ok(zips("bed-stuy").includes("11216"));
});

test("words can still come from the borough and a neighborhood", () => {
  assert.deepEqual(zips("harlem manhattan"), zips("harlem"));
  assert.deepEqual(zips("chelsea manhattan"), zips("chelsea"));
});

test("borough names, ZIP codes and partial words match, word middles don't", () => {
  for (const b of ["Brooklyn", "Queens", "Bronx", "Staten Island"]) {
    const all = features.filter(d => d.properties.borough === b).map(d => d.properties.zip);
    assert.ok(all.every(z => zips(b.toLowerCase()).includes(z)), b);
  }
  assert.deepEqual(zips("11249"), ["11211"]);
  assert.ok(zips("river").length && !zips("iverdale").length);
  assert.equal(zips(" ").length, features.length);
});
