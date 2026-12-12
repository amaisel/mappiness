// Keep the callouts in screen coordinates so they stay legible as the map zooms.
export function drawPair(layer, pair, path, transform, [width, height]) {
  layer.selectAll("*").remove();
  const points = pair.map(d => transform.apply(path.centroid(d)));
  if (points.length === 2) {
    const [[x, y], [u, v]] = points;
    const arc = `M${x},${y} Q${(x+u)/2 + (v-y)*.24},${(y+v)/2 - (u-x)*.24} ${u},${v}`;
    layer.append("path").attr("d", arc).attr("stroke", "var(--panel)").attr("stroke-width", 5).attr("fill", "none");
    layer.append("path").attr("d", arc).attr("stroke", "var(--ink)").attr("stroke-width", 2.5)
      .attr("stroke-dasharray", "6 4").attr("fill", "none");
  }
  points.forEach(([x, y], i) => {
    if (x < 0 || y < 0 || x > width || y > height) return;
    const other = points[1 - i];
    const above = !other || y < other[1];
    const color = i ? "var(--b)" : "var(--a)";
    const p = pair[i].properties;
    const label = layer.append("g");
    const box = label.append("rect").attr("height", 34).attr("rx", 17)
      .attr("fill", "var(--panel)").attr("stroke", color).attr("stroke-width", 1.5);
    const text = label.append("text").attr("class", "twin-label").attr("x", 37).attr("y", 22)
      .attr("fill", "var(--ink)").text(p.name);
    if (text.node().getComputedTextLength() > Math.min(220, width - 72)) {
      text.text(p.name.split("-")[0] + " · " + p.zip);
    }
    const w = 50 + text.node().getComputedTextLength();
    const left = Math.max(6, Math.min(width - w - 6, x - w / 2));
    const top = Math.max(4, Math.min(height - 38, y + (above ? -57 : 23)));
    label.attr("transform", `translate(${left},${top})`);
    box.attr("width", w);
    label.append("circle").attr("cx", 17).attr("cy", 17).attr("r", 13).attr("fill", color);
    label.append("text").attr("x", 17).attr("y", 22).attr("text-anchor", "middle")
      .attr("class", "twin-letter").attr("fill", "var(--panel)").text(i ? "B" : "A");
    layer.append("circle").attr("cx", x).attr("cy", y).attr("r", 7).attr("fill", color)
      .attr("stroke", "var(--panel)").attr("stroke-width", 3);
  });
}
