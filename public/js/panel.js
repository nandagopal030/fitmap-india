// The right-hand panel: India overview, a state, or a city - each a list of event cards.
import { SPORT, SPORTS, TAG, countBy, countCities } from "./data.js";
import { esc, plural, parseISO, MONTHS, WEEKDAYS, relDay, monthKey, monthLabel } from "./util.js";

const PAGE = 60;   // cards rendered per "show more"

export function renderPanel(el, view, events, { cities, onCity, onState, onBack }) {
  const head = el.querySelector(".panel-head");
  const body = el.querySelector(".panel-body");
  const dated = events.filter((e) => e.date);
  const tba = events.filter((e) => !e.date);

  let crumbs = `<button class="crumb" data-go="india">India</button>`;
  if (view.state) crumbs += `<span>›</span><button class="crumb" data-go="state">${esc(view.state)}</button>`;
  if (view.city) crumbs += `<span>›</span><span class="crumb here">${esc(view.cityName)}</span>`;

  const title = view.city ? view.cityName : view.state || "All of India";
  const sub = view.city ? view.state : view.state ? "Tap a city bubble on the map" : "Tap a state or a city bubble";
  head.innerHTML = `
    <nav class="crumbs" aria-label="Location">${crumbs}</nav>
    <h2>${esc(title)}</h2>
    <p class="sub">${esc(sub || "")}</p>
    <div class="kpis">
      <div><b>${dated.length.toLocaleString("en-IN")}</b><span>upcoming</span></div>
      <div><b>${countCities(events)}</b><span>${view.city ? "city" : "cities"}</span></div>
      <div><b>${dated.length ? relDayShort(dated[0].date) : "–"}</b><span>next event</span></div>
    </div>
    ${sportBar(events)}`;
  head.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => onBack(b.dataset.go)));

  let html = "";
  if (!view.city) {
    const top = cities.filter((c) => !view.state || c.state === view.state).slice(0, view.state ? 24 : 16);
    if (top.length) {
      html += `<section class="block"><h3>${view.state ? "Cities" : "Busiest cities"}</h3><div class="city-chips">${
        top.map((c) => `<button class="city-chip" data-city="${esc(c.key)}">${esc(c.city)}<b>${c.events.length}</b></button>`).join("")
      }</div></section>`;
    }
  }
  if (!events.length) {
    html += `<div class="empty"><div class="big">🗺️</div><p>No events match these filters here.</p>
      <p class="muted">Try “All upcoming”, include date-TBA events, or clear the type filters.</p></div>`;
  }
  html += `<section class="block events"><h3>${dated.length ? "Upcoming events" : ""}</h3><div class="list"></div></section>`;
  if (tba.length) {
    html += `<section class="block"><h3>Date to be announced <span class="muted">(${tba.length})</span></h3><div class="list tba">${tba.slice(0, 80).map(card).join("")}</div></section>`;
  }
  body.innerHTML = html;
  body.scrollTop = 0;

  body.querySelectorAll("[data-city]").forEach((b) => b.addEventListener("click", () => onCity(b.dataset.city)));

  // month-grouped cards, rendered in pages so 900 events stay smooth
  const list = body.querySelector(".events .list");
  let shown = 0;
  const more = () => {
    const slice = dated.slice(shown, shown + PAGE);
    let out = "", last = shown ? monthKey(dated[shown - 1].date) : null;
    for (const e of slice) {
      const mk = monthKey(e.date);
      if (mk !== last) { out += `<h4 class="month">${monthLabel(mk)}</h4>`; last = mk; }
      out += card(e);
    }
    list.querySelector(".more")?.remove();
    list.insertAdjacentHTML("beforeend", out);
    shown += slice.length;
    if (shown < dated.length) {
      list.insertAdjacentHTML("beforeend", `<button class="more">Show ${Math.min(PAGE, dated.length - shown)} more of ${dated.length - shown}</button>`);
      list.querySelector(".more").addEventListener("click", more);
    }
  };
  more();
}

function relDayShort(iso) {
  const r = relDay(iso);
  return r === "Today" || r === "Tomorrow" ? r : r.replace("In ", "");
}

function sportBar(events) {
  if (!events.length) return "";
  const c = countBy(events, (e) => e.sport);
  const parts = SPORTS.filter((s) => c.get(s.id));
  return `<div class="sportbar" role="img" aria-label="${parts.map((s) => `${s.label} ${c.get(s.id)}`).join(", ")}">${
    parts.map((s) => `<span class="seg s-${s.id}" style="flex:${c.get(s.id)}" title="${s.label}: ${c.get(s.id)}"></span>`).join("")
  }</div><div class="sportbar-legend">${
    parts.map((s) => `<span><i class="sw s-${s.id}"></i>${s.icon} ${s.label} <b>${c.get(s.id)}</b></span>`).join("")
  }</div>`;
}

export function card(e) {
  const sp = SPORT[e.sport] || { label: e.sport, icon: "•" };
  const d = e.date ? parseISO(e.date) : null;
  const dateTile = d
    ? `<div class="date"><span class="wd">${WEEKDAYS[d.getDay()]}</span><b>${d.getDate()}</b><span>${MONTHS[d.getMonth()]}</span></div>`
    : `<div class="date tba"><b>TBA</b></div>`;
  const hide = new Set(["brm", ...(e.distances.length ? ["marathon", "half", "10k", "5k"] : [])]);   // distances already say it
  const tags = e.tags.filter((t) => TAG[t] && !hide.has(t)).map((t) => `<span class="tag t-${t}">${esc(TAG[t].label)}</span>`).join("");
  const where = [e.area && e.area !== e.city ? e.area : "", e.city, e.state].filter(Boolean).join(", ");
  const closed = e.reg?.status === "closed", closing = e.reg?.status === "closing";
  const regLabel = closed ? "Event page ↗" : e.source === "audax" && !/event-e-/.test(e.url) ? "AIR calendar ↗" : "Register / details ↗";
  const checked = e.reg ? ` · checked ${new Date(e.reg.checked).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}` : "";
  const reg = closed
    ? `<div class="reg closed" title="${esc(e.reg.why + checked)}"><span aria-hidden="true">●</span> Registration closed</div>`
    : closing
      ? `<div class="reg closing" title="${esc(e.reg.why + checked)}"><span aria-hidden="true">●</span> Registration closes ${esc(fmtShort(e.reg.until))}</div>`
      : "";
  return `<article class="card${closed ? " is-closed" : ""}" data-id="${esc(e.id)}">
    ${dateTile}
    <div class="info">
      <div class="title"><span class="sport s-${e.sport}" title="${esc(sp.label)}">${sp.icon}</span><h5>${esc(e.name)}</h5></div>
      ${reg}
      <div class="meta">${esc(where || "Location TBA")}${e.date ? ` · <span class="rel">${relDay(e.date)}</span>` : e.dateText ? ` · ${esc(e.dateText)}` : ""}</div>
      ${e.distances.length ? `<div class="dist">${e.distances.map((x) => `<span>${esc(x)}</span>`).join("")}</div>` : ""}
      ${tags ? `<div class="tags">${tags}</div>` : ""}
      ${e.organiser ? `<div class="org">by ${esc(e.organiser)}</div>` : ""}
      <div class="actions">
        <a class="btn ${closed ? "ghost" : "primary"}" href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">${regLabel}</a>
        ${e.date ? `<button class="btn ghost ics" data-ics="${esc(e.id)}" title="Add to your calendar (.ics)">＋ Calendar</button>` : ""}
      </div>
      <div class="src">${esc(e.note || "")}${e.note ? " · " : ""}via ${esc(sourceName(e.source))}</div>
    </div>
  </article>`;
}

const fmtShort = (iso) => (iso ? parseISO(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "soon");

const sourceName = (s) => ({
  marathonindia: "Marathon India calendar", audax: "Audax India Randonneurs", aims: "AIMS certified races",
  itf: "Indian Triathlon Federation", alpha: "Alpha Racing Solution", clubs: "club calendar",
  luma: "Luma", curated: "hand-checked list",
}[s] || s);

// ------------------------------------------------------------------ Clubs view
const CLUB_SOURCE = { directory: "club directory", audax: "Audax India Randonneurs", "club calendar": "club calendar" };

export function renderClubPanel(el, view, clubs, { cities, onCity, onBack, onClubEvents }) {
  const head = el.querySelector(".panel-head");
  const body = el.querySelector(".panel-body");
  let crumbs = `<button class="crumb" data-go="india">India</button>`;
  if (view.state) crumbs += `<span>›</span><button class="crumb" data-go="state">${esc(view.state)}</button>`;
  if (view.city) crumbs += `<span>›</span><span class="crumb here">${esc(view.cityName)}</span>`;
  const place = view.city ? view.cityName : view.state || "India";
  const bySport = countBy(clubs, (c) => c.sport);
  head.innerHTML = `
    <nav class="crumbs" aria-label="Location">${crumbs}</nav>
    <h2>Clubs in ${esc(place)}</h2>
    <p class="sub">New here? Join a local group: most welcome beginners.</p>
    <div class="kpis">
      <div><b>${clubs.length}</b><span>clubs</span></div>
      <div><b>${new Set(clubs.map((c) => c.city)).size}</b><span>${view.city ? "city" : "cities"}</span></div>
      <div><b>${clubs.filter((c) => c.sessions).length}</b><span>with dated events</span></div>
    </div>
    <div class="sportbar-legend">${SPORTS.filter((s) => bySport.get(s.id)).map((s) =>
      `<span><i class="sw s-${s.id}"></i>${s.icon} ${s.label} <b>${bySport.get(s.id)}</b></span>`).join("")}</div>`;
  head.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => onBack(b.dataset.go)));

  let html = "";
  if (!view.city) {
    const top = cities.filter((c) => !view.state || c.state === view.state).slice(0, view.state ? 24 : 16);
    if (top.length) html += `<section class="block"><h3>${view.state ? "Cities" : "Cities with the most clubs"}</h3><div class="city-chips">${
      top.map((c) => `<button class="city-chip" data-city="${esc(c.key)}">${esc(c.city)}<b>${c.events.length}</b></button>`).join("")}</div></section>`;
  }
  if (!clubs.length) {
    html += `<div class="empty"><div class="big">🤝</div><p>No clubs listed here yet.</p>
      <p class="muted">Try another sport, or zoom out to the state.</p></div>`;
  }
  html += `<section class="block"><h3>${clubs.length ? "Clubs" : ""}</h3>${clubs.slice(0, 200).map(clubCard).join("")}</section>`;
  html += `<p class="fine pad">Club details come from public pages (each card says where). Contact the club through its own page before you go.</p>`;
  body.innerHTML = html;
  body.scrollTop = 0;
  body.querySelectorAll("[data-city]").forEach((b) => b.addEventListener("click", () => onCity(b.dataset.city)));
  body.querySelectorAll("[data-club-events]").forEach((b) => b.addEventListener("click", () => onClubEvents(b.dataset.clubEvents)));
}

function clubCard(c) {
  const sp = SPORT[c.sport] || { label: "Fitness", icon: "💪" };
  return `<article class="card club">
    <div class="club-ico s-${esc(c.sport)}" title="${esc(sp.label)}">${sp.icon}</div>
    <div class="info">
      <div class="title"><h5>${esc(c.name)}</h5></div>
      <div class="meta">${esc([c.city, c.state].filter(Boolean).join(", "))}</div>
      <div class="tags"><span class="tag">${esc(sp.label)}</span>${c.kind ? `<span class="tag">${esc(c.kind)}</span>` : ""}</div>
      <div class="actions">
        <a class="btn primary" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">Join / visit ↗</a>
        ${c.sessions ? `<button class="btn ghost" data-club-events="${esc(c.name)}">See their ${c.sessions} upcoming event${c.sessions === 1 ? "" : "s"}</button>` : ""}
      </div>
      <div class="src">via ${esc(CLUB_SOURCE[c.source] || c.source)}</div>
    </div>
  </article>`;
}
