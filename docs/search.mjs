const norm = (t) => (t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();

// ZIPs whose number or names match the query, as a Set. Every typed word must start
// some word of a name, so "lic" doesn't match "public".
export function search(features, query) {
  const q = norm(query);
  if (!q) return new Set(features);
  if (/^\d+$/.test(q)) return new Set(features.filter(({ properties: p }) => p.zip.startsWith(q) || p.label.includes(q)));
  const typed = q.split(" ");
  const fits = name => typed.every(w => name.split(" ").some(word => word.startsWith(w)));
  const names = ({ properties: p }) => [p.name, ...(p.hoods || []), ...(p.aka || []), p.borough].map(norm);
  // Prefer ZIPs with one name that has all the words: "brooklyn heights" is a place, not
  // every Brooklyn ZIP with a "Heights". Otherwise mix names, as in "chelsea manhattan".
  const exact = features.filter(d => names(d).some(fits));
  return new Set(exact.length ? exact : features.filter(d => fits(names(d).join(" "))));
}
