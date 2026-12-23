// Percentile rank of each value within the list, 0 to 100, with ties sharing the
// middle of their range. dir -1 flips it so that lower values rank higher.
export function percentileRanks(values, dir = 1) {
  const known = values.filter(v => v != null);
  return values.map(v => {
    if (v == null) return null;
    const below = known.filter(x => x < v).length, tied = known.filter(x => x === v).length;
    const p = (below + tied / 2) / known.length * 100;
    return dir > 0 ? p : 100 - p;
  });
}

// Weighted mean of a ZIP's percentiles. Factors not measured there (e.g. a gap in
// the tree inventory) are skipped, but at least half the weight has to be measured.
export function weightedScore(pct, weights) {
  let sum = 0, covered = 0, total = 0;
  for (const [key, weight] of Object.entries(weights)) {
    total += weight;
    if (!weight || pct[key] == null) continue;
    sum += pct[key] * weight;
    covered += weight;
  }
  return covered && covered >= total / 2 ? sum / covered : null;
}
