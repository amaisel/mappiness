import test from "node:test";
import assert from "node:assert/strict";
import { percentileRanks, weightedScore } from "../docs/score.mjs";

test("percentiles give ties the middle of their range and leave gaps out", () => {
  assert.deepEqual(percentileRanks([1, 2, null, 2, 9]), [12.5, 50, null, 50, 87.5]);
  assert.deepEqual(percentileRanks([1, 2, null, 2, 9], -1), [87.5, 50, null, 50, 12.5]);
});

test("the score is the weighted mean of the percentiles", () => {
  assert.equal(weightedScore({ trees: 90, dogs: 10 }, { trees: 3, dogs: 1 }), 70);
  assert.equal(weightedScore({ trees: 90, dogs: 10 }, { trees: 3, dogs: 0 }), 90);
});

test("unmeasured factors are skipped while half the weight is covered", () => {
  assert.equal(weightedScore({ trees: null, dogs: 10 }, { trees: 1, dogs: 1 }), 10);
  assert.equal(weightedScore({ trees: null, dogs: 10 }, { trees: 2, dogs: 1 }), null);
  assert.equal(weightedScore({ trees: 90, dogs: 10 }, { trees: 0, dogs: 0 }), null);
});
