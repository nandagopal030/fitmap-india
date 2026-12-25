// Loading, vocabulary and filtering of events. Pure functions - no DOM here.
import { todayISO, addDaysISO, monthKey } from "./util.js";

export const SPORTS = [
  { id: "running", label: "Running", icon: "🏃" },
  { id: "cycling", label: "Cycling", icon: "🚴" },
  { id: "triathlon", label: "Triathlon", icon: "🏅" },
  { id: "swimming", label: "Swimming", icon: "🏊" },
  { id: "walking", label: "Walking", icon: "🚶" },
  { id: "other", label: "Fitness & training", icon: "💪" },
];
export const SPORT = Object.fromEntries(SPORTS.map((s) => [s.id, s]));

// Event types, in the order they appear in the filter rail.
export const TAGS = [
  { id: "marathon", label: "Marathon", hint: "42.2 km" },
  { id: "half", label: "Half marathon", hint: "21.1 km" },
  { id: "10k", label: "10K" },
  { id: "5k", label: "5K & fun runs" },
  { id: "ultra", label: "Ultra", hint: "longer than a marathon" },
  { id: "extreme", label: "Extreme", hint: "75 km+, desert, altitude, 24h, 'hell' races" },
  { id: "trail", label: "Trail & mountain" },
  { id: "brevet", label: "Brevets (BRM)", hint: "Audax randonneuring rides, 200–1200 km" },
  { id: "ironman", label: "IRONMAN" },
  { id: "kids", label: "Kids" },
  { id: "women", label: "Women" },
  { id: "night", label: "Night" },
  { id: "community", label: "Community / social", hint: "untimed group runs and rides" },
  { id: "free", label: "Free" },
  { id: "training", label: "Training & camps" },
  { id: "certified", label: "Certified course", hint: "AIMS / World Athletics / ITRA" },
  { id: "virtual", label: "Virtual" },
];
export const TAG = Object.fromEntries(TAGS.map((t) => [t.id, t]));

// Two ways to run: with server.py (live /api) or as a static site (data/events.json rebuilt on a schedule).
let staticMode = false;
export const isStatic = () => staticMode;

export async function loadEvents() {
  if (!staticMode) {
    try {
      const r = await fetch("api/events", { cache: "no-store" });
      if (r.ok && (r.headers.get("content-type") || "").includes("json")) return r.json();
    } catch { /* no server: fall through to the static file */ }
    staticMode = true;
  }
  const r = await fetch("data/events.json", { cache: "no-cache" });
  if (!r.ok) throw new Error(`events: HTTP ${r.status}`);
  return r.json();
}

export async function requestRefresh() {
  const r = await fetch("api/refresh", { method: "POST", headers: { "X-FitMap": "1" } });
  if (!r.ok) throw new Error(`refresh: HTTP ${r.status}`);
  return r.json();
}

// f = { sports:Set, tags:Set, when:"30"|"90"|"all", month:"YYYY-MM"|null, tba:bool, q:string }
export function makeFilter(f, { ignoreMonth = false } = {}) {
  const today = todayISO();
  const until = f.when === "all" ? "9999" : addDaysISO(today, Number(f.when));
  const q = f.q.trim().toLowerCase();
  return (e) => {
    if (e.date) {
      if (e.date < today) return false;
      if (!ignoreMonth && f.month) {
        if (monthKey(e.date) !== f.month) return false;
      } else if (e.date > until) return false;
    } else if (!f.tba || (!ignoreMonth && f.month)) return false;
    if (f.sports.size && !f.sports.has(e.sport)) return false;
    if (f.tags.size && !e.tags.some((t) => f.tags.has(t))) return false;
    if (q && !`${e.name} ${e.city} ${e.area} ${e.state} ${e.organiser}`.toLowerCase().includes(q)) return false;
    return true;
  };
}

export const cityKey = (e) => `${e.city}|${e.state}`;
export const countCities = (events) => new Set(events.filter((e) => e.city && e.city !== "Virtual").map(cityKey)).size;

// Events with a location -> one bubble per city.
export function groupCities(events) {
  const m = new Map();
  for (const e of events) {
    if (e.lat == null) continue;
    const k = cityKey(e);
    if (!m.has(k)) m.set(k, { key: k, city: e.city, state: e.state, lat: e.lat, lon: e.lon, events: [] });
    m.get(k).events.push(e);
  }
  return [...m.values()].sort((a, b) => b.events.length - a.events.length);
}

export function countBy(events, fn) {
  const m = new Map();
  for (const e of events) for (const k of [].concat(fn(e))) if (k != null) m.set(k, (m.get(k) || 0) + 1);
  return m;
}

// Clubs: only sport + search apply (dates and event types don't describe a club).
export function makeClubFilter(f) {
  const q = f.q.trim().toLowerCase();
  return (c) => (!f.sports.size || f.sports.has(c.sport)) &&
    (!q || `${c.name} ${c.city} ${c.state} ${c.kind}`.toLowerCase().includes(q));
}
