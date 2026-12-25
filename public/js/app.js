// Wires data, filters, map, timeline and panel together.
import { SPORTS, TAGS, loadEvents, requestRefresh, isStatic, makeFilter, makeClubFilter, groupCities, countBy, cityKey, countCities } from "./data.js";
import { createMap } from "./map.js";
import { renderPanel, renderClubPanel } from "./panel.js";
import { esc, plural, timeAgo, todayISO, addDaysISO, monthKey, MONTHS, icsFor, download, debounce } from "./util.js";

const d3 = window.d3;
const $ = (s) => document.querySelector(s);
const PREFS = "fitmap-prefs-v1";

const prefs = JSON.parse(localStorage.getItem(PREFS) || "{}");
const filter = { sports: new Set(), tags: new Set(), when: prefs.when || "all", month: null, tba: !!prefs.tba, q: "" };
const view = { state: null, city: null, cityName: null };
let snapshot = { events: [], sources: [], clubs: [] };
let filtered = [], cities = [];
let layer = "events";                       // "events" | "clubs" - what the map and panel show

const map = createMap($("#map"), $("#tooltip"), {
  onState: (s) => go({ state: s }),
  onCity: (k) => goCity(k),
  onBackground: () => { if (view.city) go({ state: view.state }); },
});

// ------------------------------------------------------------------ theme + mode
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  $("#theme").textContent = t === "dark" ? "☀️" : "🌙";
  $("#theme").title = t === "dark" ? "Light theme" : "Dark theme";
  savePrefs({ theme: t });
  map.refreshColours();
}
function setMapMode(m) {
  document.querySelectorAll("#mode button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === m)));
  map.setMode(m);
  savePrefs({ mode: m });
}
function savePrefs(p) { Object.assign(prefs, p); localStorage.setItem(PREFS, JSON.stringify(prefs)); }

// ------------------------------------------------------------------ filters UI
function buildFilters() {
  $("#sport-chips").innerHTML = SPORTS.map((s) =>
    `<button class="chip" data-sport="${s.id}" aria-pressed="false"><span class="ico">${s.icon}</span>${s.label}<b></b></button>`).join("");
  $("#tag-chips").innerHTML = TAGS.map((t) =>
    `<button class="chip small" data-tag="${t.id}" aria-pressed="false" title="${esc(t.hint || "")}">${t.label}<b></b></button>`).join("");
  document.querySelectorAll("[data-sport]").forEach((b) => b.addEventListener("click", () => toggle(filter.sports, b.dataset.sport)));
  document.querySelectorAll("[data-tag]").forEach((b) => b.addEventListener("click", () => toggle(filter.tags, b.dataset.tag)));
  document.querySelectorAll("#when button").forEach((b) => b.addEventListener("click", () => {
    filter.when = b.dataset.when; filter.month = null; savePrefs({ when: filter.when }); apply();
  }));
  $("#tba").checked = filter.tba;
  $("#tba").addEventListener("change", (e) => { filter.tba = e.target.checked; savePrefs({ tba: filter.tba }); apply(); });
  $("#clear").addEventListener("click", () => {
    filter.sports.clear(); filter.tags.clear(); filter.month = null; filter.q = ""; $("#q").value = ""; apply();
  });
  $("#q").addEventListener("input", debounce((e) => { filter.q = e.target.value; apply(); }, 180));
  $("#q").addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    const q = e.target.value.trim().toLowerCase();
    if (!q) return;
    const find = (list) => list.find((x) => x.city.toLowerCase() === q) || list.find((x) => x.city.toLowerCase().startsWith(q));
    let c = find(cities);
    if (!c && (c = find(groupCities(snapshot.events.filter(makeFilter({ ...filter, q: "", sports: new Set(), tags: new Set(), month: null, when: "all", tba: true })))))) {
      filter.sports.clear(); filter.tags.clear(); filter.month = null; filter.when = "all";   // city exists, filters hid it
    }
    if (c) { filter.q = ""; e.target.value = ""; apply(); goCity(c.key); }
    else toast(`No events found for “${e.target.value.trim()}”`);
  });
}

function toggle(set, v) { set.has(v) ? set.delete(v) : set.add(v); apply(); }

function updateFilterCounts() {
  // counts shown on each chip = what you would get by adding that chip to the current filters
  const base = snapshot.events.filter(makeFilter({ ...filter, sports: new Set(), tags: new Set() }));
  const bySport = layer === "clubs"
    ? countBy((snapshot.clubs || []).filter(makeClubFilter({ ...filter, sports: new Set() })), (c) => c.sport)
    : countBy(base.filter((e) => !filter.tags.size || e.tags.some((t) => filter.tags.has(t))), (e) => e.sport);
  const byTag = countBy(base.filter((e) => !filter.sports.size || filter.sports.has(e.sport)), (e) => e.tags);
  document.querySelectorAll("[data-sport]").forEach((b) => {
    const n = bySport.get(b.dataset.sport) || 0;
    b.querySelector("b").textContent = n;
    b.setAttribute("aria-pressed", String(filter.sports.has(b.dataset.sport)));
    b.classList.toggle("zero", !n);
    if (!n && !filter.sports.has(b.dataset.sport)) b.title = layer === "clubs" ? "No clubs listed for this yet" : "No open data source lists these yet";
    else b.removeAttribute("title");
  });
  document.querySelectorAll("[data-tag]").forEach((b) => {
    const n = byTag.get(b.dataset.tag) || 0;
    b.querySelector("b").textContent = n;
    b.setAttribute("aria-pressed", String(filter.tags.has(b.dataset.tag)));
    b.classList.toggle("zero", !n);
  });
  document.querySelectorAll("#when button").forEach((b) =>
    b.setAttribute("aria-pressed", String(!filter.month && b.dataset.when === filter.when)));
  $("#clear").hidden = !(filter.sports.size || filter.tags.size || filter.month || filter.q);
}

// ------------------------------------------------------------------ timeline (events per month, next 12 months)
function drawTimeline() {
  const el = $("#timeline");
  const evs = snapshot.events.filter(makeFilter({ ...filter, when: "all" }, { ignoreMonth: true })).filter((e) => e.date);
  const counts = countBy(evs, (e) => monthKey(e.date));
  const start = todayISO().slice(0, 7);
  const months = [];
  for (let i = 0, [y, m] = start.split("-").map(Number); i < 12; i++) {
    months.push(`${y}-${String(m).padStart(2, "0")}`);
    if (++m > 12) { m = 1; y++; }
  }
  const data = months.map((k) => ({ k, n: counts.get(k) || 0 }));
  const max = d3.max(data, (d) => d.n) || 1;
  el.innerHTML = data.map((d) => {
    const [y, m] = d.k.split("-").map(Number);
    const h = d.n ? Math.max(6, (d.n / max) * 100) : 2;
    return `<button class="tl-bar${filter.month === d.k ? " on" : ""}${d.n ? "" : " empty"}" data-month="${d.k}"
      aria-pressed="${filter.month === d.k}" aria-label="${MONTHS[m - 1]} ${y}: ${plural(d.n, "event")}" title="${MONTHS[m - 1]} ${y}: ${plural(d.n, "event")}">
      <span class="n">${d.n || ""}</span><span class="bar" style="height:${h}%"></span><span class="lbl">${MONTHS[m - 1]}${m === 1 ? `<i>${String(y).slice(2)}</i>` : ""}</span></button>`;
  }).join("");
  el.querySelectorAll(".tl-bar").forEach((b) => b.addEventListener("click", () => {
    filter.month = filter.month === b.dataset.month ? null : b.dataset.month;
    apply();
  }));
}

// ------------------------------------------------------------------ apply filters -> map + panel
function apply() {
  const clubsMode = layer === "clubs";
  filtered = clubsMode ? (snapshot.clubs || []).filter(makeClubFilter(filter)) : snapshot.events.filter(makeFilter(filter));
  cities = groupCities(filtered);
  map.setNoun(clubsMode ? "club" : "event");
  map.setData(cities, countBy(filtered, (e) => e.state));
  updateFilterCounts();
  if (!clubsMode) drawTimeline();
  const states = new Set(filtered.map((e) => e.state).filter(Boolean)).size;
  const n = clubsMode ? filtered.length : filtered.filter((e) => e.date).length;
  $("#count").innerHTML = `<b>${n.toLocaleString("en-IN")}</b> ${clubsMode ? "clubs" : "events"} · <b>${countCities(filtered)}</b> cities · <b>${states}</b> states`;
  renderCurrent();
}

function renderCurrent() {
  let items = filtered;
  if (view.state) items = items.filter((e) => e.state === view.state);
  if (view.city) items = items.filter((e) => cityKey(e) === view.city);
  const opts = {
    cities,
    onCity: goCity,
    onBack: (where) => (where === "india" ? go({}) : go({ state: view.state })),
    onClubEvents: (name) => {                 // "See their upcoming events": events layer, searched by club
      filter.q = name; $("#q").value = name;
      setLayer("events");
    },
  };
  if (layer === "clubs") renderClubPanel($("#panel"), view, items, opts);
  else renderPanel($("#panel"), view, items, opts);
}

function setLayer(l) {
  layer = l;
  document.body.classList.toggle("layer-clubs", l === "clubs");
  document.querySelectorAll("#layer button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.layer === l)));
  apply();
}

const allPlaces = () => groupCities([...snapshot.events, ...(snapshot.clubs || [])]);

// ------------------------------------------------------------------ navigation (+ shareable #hash)
function go({ state = null, city = null, cityName = null } = {}, { animate = true, push = true } = {}) {
  Object.assign(view, { state, city, cityName });
  map.select({ state, city }, { animate });
  renderCurrent();
  if (push) {
    const h = city ? `#/${encodeURIComponent(state || "")}/${encodeURIComponent(cityName)}` : state ? `#/${encodeURIComponent(state)}` : "#/";
    if (location.hash !== h) history.replaceState(null, "", h);
  }
  document.body.classList.toggle("has-selection", !!state);
}

function goCity(key, opts) {
  const c = cities.find((x) => x.key === key) || allPlaces().find((x) => x.key === key);
  if (!c) return;
  go({ state: c.state, city: c.key, cityName: c.city }, opts);
}

function fromHash() {
  const [, st, ct] = location.hash.split("/").map((x) => decodeURIComponent(x || ""));
  if (ct) {
    const c = allPlaces().find((x) => x.city.toLowerCase() === ct.toLowerCase() && (!st || x.state === st));
    if (c) return goCity(c.key, { animate: true, push: false });
  }
  go({ state: st || null }, { push: false });
}

// ------------------------------------------------------------------ sources + refresh
function renderSources() {
  $("#sources").innerHTML = snapshot.sources.map((s) => `
    <li class="${s.ok === false ? "bad" : s.ok ? "ok" : ""}">
      <span class="dot" aria-hidden="true"></span>
      <div><b>${s.home ? `<a href="${esc(s.home)}" target="_blank" rel="noopener noreferrer">${esc(s.title)}</a>` : esc(s.title)}</b>
      <small>${s.count.toLocaleString("en-IN")} events · ${s.ok === false ? `<span class="err" title="${esc(s.error)}">last fetch failed - showing saved copy</span>` : `updated ${timeAgo(s.fetchedAt)}`}</small></div>
    </li>`).join("");
  const newest = snapshot.sources.map((s) => s.fetchedAt).filter(Boolean).sort().pop();
  $("#updated").textContent = snapshot.refreshing ? "Refreshing…" : `Updated ${timeAgo(newest)}`;
  $("#refresh").classList.toggle("spin", !!snapshot.refreshing);
}

async function refreshNow() {
  $("#refresh").classList.add("spin");
  $("#updated").textContent = "Refreshing…";
  try {
    await requestRefresh();
    await pollUntilDone();
  } catch (e) {
    toast(`Refresh failed: ${e.message}`);
  }
}

async function pollUntilDone() {
  for (let i = 0; i < 60; i++) {
    await new Promise((r) => setTimeout(r, i ? 2000 : 600));
    snapshot = await loadEvents();
    if (!snapshot.refreshing) break;
  }
  renderSources();
  apply();
  toast(`Sources refreshed · ${plural(snapshot.events.length, "event")} in total`);
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.hidden = true), 3800);
}

// ------------------------------------------------------------------ boot
async function boot() {
  setTheme(prefs.theme || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
  $("#theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  document.querySelectorAll("#mode button").forEach((b) => b.addEventListener("click", () => setMapMode(b.dataset.mode)));
  document.querySelectorAll("#layer button").forEach((b) => b.addEventListener("click", () => setLayer(b.dataset.layer)));
  $("#zoom-in").addEventListener("click", () => map.zoomBy(1.6));
  $("#zoom-out").addEventListener("click", () => map.zoomBy(1 / 1.6));
  $("#zoom-home").addEventListener("click", () => go({}));
  $("#refresh").addEventListener("click", refreshNow);
  $("#panel").addEventListener("click", (e) => {
    const b = e.target.closest("[data-ics]");
    if (!b) return;
    const ev = snapshot.events.find((x) => x.id === b.dataset.ics);
    if (ev) download(`${ev.name.replace(/[^\w]+/g, "-").slice(0, 60)}.ics`, icsFor(ev));
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.activeElement?.id !== "q") view.city ? go({ state: view.state }) : go({});
    if (e.key === "/" && document.activeElement?.tagName !== "INPUT") { e.preventDefault(); $("#q").focus(); }
  });
  window.addEventListener("hashchange", fromHash);
  buildFilters();

  try {
    const [geo, snap] = await Promise.all([
      fetch("data/india-states.geojson").then((r) => r.json()),
      loadEvents(),
    ]);
    snapshot = snap;
    if (isStatic()) {                    // hosted copy: data is rebuilt every 6 h by the publisher, no live refresh
      $("#refresh").hidden = true;
    }
    map.setStates(geo);
    setMapMode(prefs.mode || "colour");
    renderSources();
    apply();
    fromHash();
    $("#loading").classList.add("done");
    if (snapshot.refreshing || !snapshot.events.length) pollUntilDone();
    setInterval(async () => { snapshot = await loadEvents(); renderSources(); }, 5 * 60 * 1000);
  } catch (e) {
    $("#loading").innerHTML = `<p>Could not load data: ${esc(e.message)}</p><p class="muted">Is the server running? Start it with run.bat.</p>`;
  }
}

boot();
