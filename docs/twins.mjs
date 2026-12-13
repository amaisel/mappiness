// Two ZIPs can have the same overall score for opposite reasons. Compare
// factor by factor, using only measurements available in both ZIPs.
export function findTwins(features, origin, scope, weights) {
  const active = Object.entries(weights).filter(([, w]) => w > 0);
  const total = active.reduce((sum, [, w]) => sum + w, 0);
  const matches = [];
  for (const zip of features) {
    if (zip === origin) continue;
    if (scope === "Other" ? zip.properties.borough === origin.properties.borough
        : scope !== "All" && zip.properties.borough !== scope) continue;
    let gap = 0, covered = 0;
    for (const [key, weight] of active) {
      const a = origin.pct[key], b = zip.pct[key];
      if (a == null || b == null) continue;
      gap += weight * Math.abs(a - b);
      covered += weight;
    }
    // Same coverage rule as the happiness score.
    if (covered && covered >= total / 2) matches.push({ zip, similarity: 100 - gap / covered });
  }
  return matches.sort((a, b) => b.similarity - a.similarity ||
    a.zip.properties.zip.localeCompare(b.zip.properties.zip));
}

// The scope in which B can be compared with A: the current one if B is in it,
// otherwise All NYC, or null if the two ZIPs don't share enough data.
export function scopeFor(origin, match, scope, weights) {
  if (findTwins([match], origin, scope, weights).length) return scope;
  return findTwins([match], origin, "All", weights).length ? "All" : null;
}

// Share the inputs, so another browser can reproduce a comparison even
// with different saved preferences. Only accept known ZIPs and controls.
export function twinLink(origin, match, scope, factors, weights) {
  const params = new URLSearchParams({ from: origin.properties.zip, to: match.properties.zip, scope });
  for (const f of factors) {
    params.set(f.key, weights[f.key]);
    if (f.modes) params.set(f.key + "Mode", f.mode);
  }
  return "#twins?" + params;
}

export function readTwinLink(hash, features, scopes, factors) {
  if (!hash.startsWith("#twins?")) return null;
  const params = new URLSearchParams(hash.slice(7));
  const lookup = (key) => features.find(d => d.properties.zip === params.get(key));
  const origin = lookup("from"), match = lookup("to"), scope = params.get("scope");
  if (!origin || !match || !scopes.includes(scope)) return null;
  const weights = {}, modes = {};
  for (const f of factors) {
    const w = params.get(f.key);
    if (!/^(?:[0-9]|10)$/.test(w)) return null;
    weights[f.key] = Number(w);
    if (f.modes) {
      const mode = params.get(f.key + "Mode");
      if (!f.modes.some(m => m.id === mode)) return null;
      modes[f.key] = mode;
    }
  }
  return { origin, match, scope, weights, modes };
}
