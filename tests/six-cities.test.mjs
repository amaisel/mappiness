import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const site = new URL("../docs/six-cities/", import.meta.url);
const { profiles, runs } = JSON.parse(
  readFileSync(new URL("study.json", site)),
);
const places = Object.values(profiles);
const cities = new Set(places.map((p) => p.city));

test("each city has 24 distinct tiles in a 6 by 4 map sheet", () => {
  assert.equal(cities.size, 6);
  for (const city of cities) {
    const tiles = places.filter((p) => p.city === city).map((p) => p.tile);
    assert.deepEqual(
      tiles,
      Array.from({ length: 24 }, (_, i) => i),
    );
    const png = readFileSync(new URL(`maps/${city}.png`, site));
    assert.equal(png.readUInt32BE(16), 6 * 480);
    assert.equal(png.readUInt32BE(20), 4 * 480);
  }
});

test("every origin has three distinct matches in each other city", () => {
  assert.equal(runs.length, places.length * (cities.size - 1));
  assert.equal(
    new Set(runs.map((r) => r.source_id + "/" + r.target)).size,
    runs.length,
  );
  const reviewed = runs.filter((r) => r.review);
  assert.equal(reviewed.length, 30);
  assert.equal(
    new Set(reviewed.map((r) => r.source + "/" + r.target)).size,
    30,
  );
  for (const r of runs) {
    assert.equal(profiles[r.source_id].city, r.source);
    assert.notEqual(r.source, r.target);
    assert.equal(new Set([r.first_id, r.second_id, r.third_id]).size, 3);
    for (const key of ["first", "second", "third"]) {
      const place = profiles[r[key + "_id"]];
      assert.equal(place.city, r.target);
      assert.equal(place.name, r[key]);
    }
    if (r.review) assert.ok(r.notes.trim());
  }
});

test("reported sensitivity counts agree with the ten perturbations", () => {
  for (const r of runs) {
    const ranks = Object.entries(r)
      .filter(([k]) => k.endsWith("_rank"))
      .map(([, v]) => v);
    assert.equal(ranks.length, 10);
    assert.ok(ranks.every((v) => Number.isInteger(v) && v > 0 && v <= 24));
    assert.equal(r.wins, ranks.filter((v) => v === 1).length);
    assert.equal(r.top3, ranks.filter((v) => v <= 3).length);
  }
  assert.equal(runs.filter((r) => r.wins >= 8).length, 315);
  assert.equal(runs.filter((r) => r.top3 >= 8).length, 645);
});
