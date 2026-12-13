import test from "node:test";
import assert from "node:assert/strict";
import { findTwins, readTwinLink, scopeFor, twinLink } from "../docs/twins.mjs";

const zip = (zip, borough, trees, parks) => ({ properties: { zip, borough }, pct: { trees, parks } });
const start = zip("11215", "Brooklyn", 90, 10);
const opposite = zip("10001", "Manhattan", 10, 90);
const similar = zip("11103", "Queens", 80, 30);
const neighbor = zip("11217", "Brooklyn", 90, 10);
const gap = zip("10044", "Manhattan", null, 10);
const city = [start, opposite, similar, neighbor, gap];
const weights = { trees: 3, parks: 1 };

test("compares individual percentiles, even for equal overall scores", () => {
  assert.deepEqual(findTwins(city, start, "Other", weights), [
    { zip: similar, similarity: 87.5 }, { zip: opposite, similarity: 20 }
  ]);
});

test("excludes the origin, accepts any borough including its own, and orders ties by ZIP", () => {
  const same = zip("10002", "Manhattan", 90, 10);
  assert.deepEqual(findTwins(city, start, "Brooklyn", weights), [{ zip: neighbor, similarity: 100 }]);
  assert.deepEqual(findTwins(city, start, "Manhattan", weights), [{ zip: opposite, similarity: 20 }]);
  const matches = findTwins([...city, same], start, "All", weights);
  assert.deepEqual(matches.map(m => m.zip), [same, neighbor, similar, opposite]);
});

test("uses only shared data, requiring at least half the weight in either direction", () => {
  assert.deepEqual(findTwins(city, gap, "All", weights), []);
  assert.deepEqual(findTwins([gap], start, "Other", { trees: 1, parks: 1 }), [{ zip: gap, similarity: 100 }]);
  assert.deepEqual(findTwins([start], gap, "Other", { trees: 0, parks: 1 }), [{ zip: start, similarity: 100 }]);
  assert.deepEqual(findTwins(city, start, "All", { trees: 0, parks: 0 }), []);
});

test("share links round trip and reject bad controls", () => {
  const factors = [{key: "trees"}, {key: "parks", mode: "near", modes: [{id: "near"}, {id: "acres"}]}];
  const link = twinLink(start, similar, "Other", factors, weights);
  const read = hash => readTwinLink(hash, city, ["Other", "All"], factors);
  assert.deepEqual(read(link), { origin: start, match: similar, scope: "Other", weights, modes: { parks: "near" } });
  for (const bad of ["", link.replace("11215", "99999"), link.replace("Other", "Mars"),
    link.replace("near", "far"), link.replace("trees=3", "trees=11"), link.replace("parks=1", "")]) {
    assert.equal(read(bad), null);
  }
});

test("widens to All NYC when B is outside the scope, and gives up when B lacks the data", () => {
  assert.equal(scopeFor(start, similar, "Other", weights), "Other");
  assert.equal(scopeFor(start, neighbor, "Other", weights), "All");
  assert.equal(scopeFor(start, similar, "Brooklyn", weights), "All");
  assert.equal(scopeFor(gap, start, "Other", weights), null);
  assert.equal(scopeFor(start, start, "All", weights), null);
});
