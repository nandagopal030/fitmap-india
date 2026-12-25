// The India map: state shapes, city bubbles, zoom, hover, intro animation. Uses the global d3.
import { esc, plural } from "./util.js";

const d3 = window.d3;
const MAX_ZOOM = 40;

export function createMap(svgEl, tooltipEl, { onState, onCity, onBackground }) {
  const svg = d3.select(svgEl);
  const root = svg.append("g").attr("class", "map-root");
  const gStates = root.append("g").attr("class", "states");
  const gBubbles = root.append("g").attr("class", "bubbles");
  const gLabels = root.append("g").attr("class", "labels");
  const tip = d3.select(tooltipEl);

  let features = [], cities = [], stateCounts = new Map();
  let relabelTimer = null;
  let noun = "event";
  let mode = "colour", selectedState = null, selectedCity = null, k = 1, introDone = false;
  const projection = d3.geoMercator();
  const path = d3.geoPath(projection);
  const radius = d3.scaleSqrt().range([2.5, 15]);
  // on-screen size grows gently with zoom (k^0.25) instead of exploding
  const rr = (d) => radius(d.events.length) / Math.pow(k, 0.75);

  const zoom = d3.zoom()
    // touch: one finger scrolls the page, two fingers pan/pinch the map (taps still select)
    .filter((ev) => (ev.type.startsWith("touch") ? ev.touches.length > 1 : (!ev.ctrlKey || ev.type === "wheel") && !ev.button))
    .scaleExtent([1, MAX_ZOOM])
    .on("zoom", (ev) => {
      root.attr("transform", ev.transform);
      k = ev.transform.k;
      restyleForZoom();
      clearTimeout(relabelTimer);
      relabelTimer = setTimeout(drawLabels, 120);
    });
  svg.call(zoom).on("dblclick.zoom", null);
  svg.on("click", (ev) => { if (ev.target === svgEl) onBackground(); });

  // ------------------------------------------------------------------ layout
  function size() {
    const r = svgEl.getBoundingClientRect();
    return [Math.max(r.width, 300), Math.max(r.height, 300)];
  }

  function fit() {
    const [w, h] = size();
    svg.attr("viewBox", `0 0 ${w} ${h}`);
    projection.fitExtent([[16, 16], [w - 16, h - 16]], { type: "FeatureCollection", features });
    zoom.extent([[0, 0], [w, h]]).translateExtent([[-w * 0.5, -h * 0.5], [w * 1.5, h * 1.5]]);
    gStates.selectAll("path").attr("d", path);
    drawBubbles(false);
  }

  // ------------------------------------------------------------------ states
  function setStates(geo) {
    features = geo.features;
    const paths = gStates.selectAll("path").data(features, (d) => d.properties.name).join("path")
      .attr("class", (d) => `state c${d.properties.ci}`)
      .attr("tabindex", 0)
      .attr("role", "button")
      .attr("aria-label", (d) => d.properties.name)
      .on("pointerenter", (ev, d) => showTip(ev, stateTip(d)))
      .on("pointermove", moveTip)
      .on("pointerleave", hideTip)
      .on("click", (ev, d) => { ev.stopPropagation(); onState(d.properties.name); })
      .on("keydown", (ev, d) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); onState(d.properties.name); } });
    fit();
    // intro: states rise in from west to east
    const xs = features.map((f) => path.centroid(f)[0]).filter(Number.isFinite);
    const [x0, x1] = d3.extent(xs);
    svg.classed("intro", true);
    paths.style("opacity", 0).style("transform", "scale(0.6)")
      .transition("intro").delay((d) => 80 + 700 * ((path.centroid(d)[0] - x0) / (x1 - x0 || 1)) || 0)
      .duration(650).ease(d3.easeBackOut.overshoot(1.2))
      .style("opacity", 1).style("transform", "scale(1)")
      .on("end", function () { d3.select(this).style("opacity", null).style("transform", null); });
    setTimeout(() => { introDone = true; svg.classed("intro", false); }, 1700);
  }

  function stateTip(d) {
    const n = stateCounts.get(d.properties.name) || 0;
    return `<strong>${esc(d.properties.name)}</strong><span>${n ? plural(n, noun) : `No ${noun}s match`}</span>`;
  }

  // ------------------------------------------------------------------ data
  function setData(cityGroups, counts) {
    cities = cityGroups;
    stateCounts = counts;
    radius.domain([1, Math.max(5, d3.max(cities, (c) => c.events.length) || 1)]);
    paintStates();
    drawBubbles(true);
  }

  function paintStates() {
    const max = d3.max([...stateCounts.values()]) || 1;
    const heat = d3.scaleSequentialSqrt([0, max], (t) => d3.interpolateRgb(cssVar("--heat-lo"), cssVar("--heat-hi"))(t));
    gStates.selectAll("path")
      .classed("heat", mode === "heat")
      .transition("paint").duration(600)
      .style("fill", (d) => (mode === "heat" ? heat(stateCounts.get(d.properties.name) || 0) : null));
    updateLegend(max);
  }

  function setMode(m) { mode = m; paintStates(); }

  function updateLegend(max) {
    const lg = document.getElementById("heat-legend");
    if (!lg) return;
    lg.hidden = mode !== "heat";
    lg.querySelector(".max").textContent = max.toLocaleString("en-IN");
  }

  // ------------------------------------------------------------------ bubbles
  function drawBubbles(animate) {
    if (!features.length) return;
    const data = cities.map((c) => ({ ...c, xy: projection([c.lon, c.lat]) }));
    const sel = gBubbles.selectAll("g.bubble").data(data, (d) => d.key);
    sel.exit().transition().duration(300).attr("opacity", 0).remove();
    const enter = sel.enter().append("g").attr("class", "bubble").attr("opacity", 0);
    enter.append("circle").attr("class", "pulse");
    enter.append("circle").attr("class", "dot");
    const all = enter.merge(sel)
      .attr("transform", (d) => `translate(${d.xy[0]},${d.xy[1]})`)
      .attr("tabindex", 0).attr("role", "button")
      .attr("aria-label", (d) => `${d.city}: ${plural(d.events.length, noun)}`)
      .on("pointerenter", (ev, d) => showTip(ev, `<strong>${esc(d.city)}</strong><span>${plural(d.events.length, noun)} · ${esc(d.state || "")}</span>`))
      .on("pointermove", moveTip)
      .on("pointerleave", hideTip)
      .on("click", (ev, d) => { ev.stopPropagation(); onCity(d.key); })
      .on("keydown", (ev, d) => { if (ev.key === "Enter") onCity(d.key); });
    all.sort((a, b) => b.events.length - a.events.length);         // small bubbles on top
    const t = all.transition().duration(animate ? 700 : 0).delay((d, i) => (animate && !introDone ? 900 + i * 4 : 0)).attr("opacity", 1);
    t.select("circle.dot").attr("r", rr);
    all.select("circle.pulse").attr("r", rr);
    markSelection();
    drawLabels();
  }

  function drawLabels() {
    const pool = selectedState ? cities.filter((c) => c.state === selectedState).slice(0, 30) : cities.slice(0, 14);
    const placed = [], data = [];
    for (const c of pool) {                       // biggest first; skip labels that would overlap
      const xy = projection([c.lon, c.lat]);
      const sx = xy[0] * k, sy = xy[1] * k - rr(c) * k - 4;
      const w = c.city.length * 7 + 6, h = 14;
      const box = [sx - w / 2, sy - h, sx + w / 2, sy];
      if (placed.some((b) => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) continue;
      placed.push(box);
      data.push({ ...c, xy });
      if (data.length >= (selectedState ? 16 : 10)) break;
    }
    gLabels.selectAll("text").data(data, (d) => d.key).join(
      (en) => en.append("text").attr("opacity", 0).call((s) => s.transition().duration(500).attr("opacity", 1)),
      (up) => up,
      (ex) => ex.transition().duration(200).attr("opacity", 0).remove(),
    )
      .attr("x", (d) => d.xy[0]).attr("y", (d) => d.xy[1])
      .attr("dy", (d) => -rr(d) - 4 / k)
      .style("font-size", `${12 / k}px`)
      .style("stroke-width", `${3 / k}px`)
      .text((d) => d.city);
  }

  function restyleForZoom() {
    gStates.selectAll("path").style("stroke-width", `${0.8 / k}px`);
    gBubbles.selectAll("circle").attr("r", (d) => rr(d)).style("stroke-width", `${1.5 / k}px`);
    gLabels.selectAll("text")
      .style("font-size", `${12 / k}px`).style("stroke-width", `${3 / k}px`)
      .attr("dy", (d) => -rr(d) - 4 / k);
  }

  function markSelection() {
    gStates.selectAll("path")
      .classed("selected", (d) => d.properties.name === selectedState)
      .classed("dim", (d) => !!selectedState && d.properties.name !== selectedState);
    gBubbles.selectAll("g.bubble")
      .classed("selected", (d) => d.key === selectedCity)
      .classed("dim", (d) => (!!selectedState && d.state !== selectedState) || (!!selectedCity && d.key !== selectedCity));
  }

  // ------------------------------------------------------------------ selection + zoom
  function select({ state = null, city = null } = {}, { animate = true } = {}) {
    selectedState = state;
    selectedCity = city;
    markSelection();
    drawLabels();
    const dur = animate ? 950 : 0;
    if (city) {
      const c = cities.find((x) => x.key === city);
      if (c) return zoomToPoint(projection([c.lon, c.lat]), Math.min(9, Math.max(stateZoom(state) * 1.15, 4)), dur);
    }
    if (state) {
      const f = features.find((x) => x.properties.name === state);
      if (f) return zoomToBounds(path.bounds(f), dur);
    }
    const [w, h] = size();
    svg.transition().duration(dur).ease(d3.easeCubicInOut).call(zoom.transform, d3.zoomIdentity, [w / 2, h / 2]);
  }

  function stateZoom(state) {
    const f = state && features.find((x) => x.properties.name === state);
    if (!f) return 1;
    const [[x0, y0], [x1, y1]] = path.bounds(f);
    const [w, h] = size();
    return Math.min(MAX_ZOOM, 0.82 / Math.max((x1 - x0) / w, (y1 - y0) / h));
  }

  function zoomToBounds([[x0, y0], [x1, y1]], dur) {
    const [w, h] = size();
    const s = Math.min(MAX_ZOOM, 0.82 / Math.max((x1 - x0) / w, (y1 - y0) / h));
    zoomToPoint([(x0 + x1) / 2, (y0 + y1) / 2], s, dur);
  }

  function zoomToPoint([x, y], s, dur) {
    const [w, h] = size();
    const t = d3.zoomIdentity.translate(w / 2, h / 2).scale(s).translate(-x, -y);
    svg.transition().duration(dur).ease(d3.easeCubicInOut).call(zoom.transform, t);
  }

  function zoomBy(f) { svg.transition().duration(350).call(zoom.scaleBy, f); }

  // ------------------------------------------------------------------ tooltip
  function showTip(ev, html) { tip.html(html).attr("hidden", null); moveTip(ev); }
  function moveTip(ev) {
    const pad = 14, node = tip.node(), r = svgEl.getBoundingClientRect();
    let x = ev.clientX - r.left + pad, y = ev.clientY - r.top + pad;
    if (x + node.offsetWidth > r.width) x -= node.offsetWidth + pad * 2;
    if (y + node.offsetHeight > r.height) y -= node.offsetHeight + pad * 2;
    tip.style("transform", `translate(${x}px, ${y}px)`);
  }
  function hideTip() { tip.attr("hidden", true); }

  new ResizeObserver(() => { if (features.length) { fit(); select({ state: selectedState, city: selectedCity }, { animate: false }); } })
    .observe(svgEl);

  return { setStates, setData, setMode, select, zoomBy, refreshColours: paintStates, setNoun: (n) => { noun = n; } };
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
