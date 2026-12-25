# FitMap India

A live map of running, cycling, triathlon and walking events across India.
Each state has its own colour. Bubbles show how many events each city has.
Click a state to zoom in, or click a city (say Chennai) to see every event there, with dates, distances and a **Register** link to the organiser's page.

## Run it

Double-click **`run.bat`**. It starts a small local server and opens <http://127.0.0.1:8770> in your browser.
Close the black window to stop it.

```
python server.py                 # same thing
python server.py --no-browser --port 8771
```

It needs only Python 3.12. No `pip install`, no API keys, no accounts.

## Using it

| Do this | What happens |
|---|---|
| Click a **state** | The map zooms to it and the panel lists its cities and events |
| Click a **city bubble** (or a city chip) | The panel shows that city's events, grouped by month |
| Type a city and press **Enter** (`/` focuses search) | The map flies to that city |
| **Sport** / **Event type** chips | Filter the map, timeline and list together. The number on each chip is how many events you'd get if you added it |
| **Events by month** bars | Click a month to show only that month |
| **States / Heat** | Switch between a colourful political map and a single-colour map where darker = more events |
| **＋ Calendar** | Download an `.ics` file for Google, Outlook or Apple calendar |
| **⟳** | Fetch every source again now. It also refreshes on its own every 6 hours (local only) |
| **Filters** button | Show or hide the filter column. The badge counts active filters; on a phone it opens as a drawer |
| **● Updated … ▾** (top right) | Drop-down list of every live source, whether it worked on the last run, and when the next update is |
| **☀ / 🖥 / ☾** | Light, match-your-device, or dark theme |
| **📍** (map corner) | Jump to the nearest city with events. Your browser asks first; the location never leaves your device |
| **Registration closed / closes …** badges | Read from the organiser's own event page (see below). **Hide closed registrations** filters them out |
| **Esc** | Go back one level (city → state → India) |
| **📅 Events / 🤝 Clubs** | Switch the whole map between dated events and the **clubs directory**: local running, cycling, swimming, triathlon, walking and fitness groups you can join. Each club has a **Join / visit** link, and **See their N upcoming events** jumps back to that club's dated events |

Links are shareable. For example, `http://127.0.0.1:8770/#/Tamil%20Nadu/Chennai` opens Chennai directly.

## Where the data comes from

India has **no free, open, official API** for sports events. I checked:
- **Eventbrite**: removed its public search in 2020.
- **allevents.in**: forbids scraping; its API needs a key.
- **Meetup**: needs OAuth.
- **PredictHQ**: commercial.
- **RunDida**: mostly international.

So the app reads these open sources instead. Each one was checked first: the site's robots.txt allows it, or it is a feed made for subscribing.

| Source | What it gives | How |
|---|---|---|
| [Marathon India calendar](https://github.com/IndianRunners/marathonindia) | About 680 runs: marathons, halves, 10K/5K, ultras, trail, kids, women's, night, community runs | Open `races.json`, refreshed by its maintainers every 8 h |
| [AIMS](https://aims-worldrunning.org/calendar.html) | Certified Indian marathons (Mumbai, Delhi, Kolkata, Chennai…) | Their public calendar feed (`events.ics`), India only |
| [Indian Triathlon Federation](https://www.triathlonindia.com/events/event-calendar) | Official national triathlons and aquathlons | The federation's event calendar page |
| [Alpha Racing Solution](https://alpharacingsolution.com/race/upcoming) | About 20 races: runs, cyclothons, sea swims, triathlons | Its upcoming-races page plus each race's calendar file |
| [Audax India Randonneurs](https://www.audaxindia.in/) | Every official brevet (BRM 200–1200 km) from about 80 clubs | The public yearly calendar table |
| **Club calendars** (`data/club-calendars.json`) | Weekly club rides, runs, workouts and walks (Hyderabad, Delhi, Bengaluru, Pune, Mumbai, Surat…) | Each club's public calendar feed |
| [Luma](https://luma.com/) city pages | Run clubs and community fitness events | The event data embedded in the city pages (fitness only) |
| `data/curated-events.json` | Hand-checked extras: IRONMAN 70.3 Chennai, Fit India Sundays on Cycle (free, every Sunday) | A file you edit |

Checked and **not used**, because the site asks programs not to read it:
- intervals.icu: robots.txt blocks all bots.
- ironman.com and timeoutdoors: they block AI agents.
- Zen Mountain: its API refuses non-browser clients.
- ahotu: refuses automated requests.

**Nothing is invented.** Every event comes from one of these sources and links back to it.
A source that fails keeps showing its last good copy, marked in red under *Live sources*.
When two sources list the same race (same day, same city, nearly the same name), it appears once.

### Adding a club's calendar (e.g. Chennai Cyclists)

If a club publishes a calendar, add its link to `data/club-calendars.json`:
- **Meetup group:** `https://www.meetup.com/<group-name>/events/ical/`
- **Luma calendar:** `https://api.lu.ma/ics/get?entity=calendar&id=cal-XXXX`
- **Google Calendar:** in the calendar's settings, copy the *Public address in iCal format*.

```json
{ "name": "Chennai Cyclists", "ics": "<calendar link>", "page": "<club page>",
  "city": "Chennai", "state": "Tamil Nadu", "sport": "cycling", "tags": [], "note": "Club ride" }
```

Then press ⟳. Clubs that only post on WhatsApp, Instagram or Facebook have no calendar a program can read.

### Adding events by hand (swimming, IRONMAN, camps…)

Open `data/curated-events.json` and add to `"events"`, copying the `example` block.
Add `"repeat": "weekly"` for something that happens every week.
Only add events you've checked on the organiser's own page.

### Adding a new source

Create `fitmap/sources/<name>.py` with `NAME`, `TITLE`, `HOME` and a `fetch()` that returns `make_event(...)` dicts, then add it to `ALL` in `fitmap/sources/__init__.py`.
That's all: geocoding, sport and type tags, de-duplication, caching and the UI come for free.

## How it works (the tour)

```
run.bat ─► server.py ─┬─ GET  /             → public/ (map UI)
                      ├─ GET  /api/events   → Store.snapshot()   (served from cache, instant)
                      └─ POST /api/refresh  → Store.refresh()    (background thread)

Store.refresh()  for each source:  fetch() ─► [make_event ─► locate() + classify()] ─► data/events-cache.json
```

1. **Fetch** (`fitmap/sources/`). Each adapter downloads its source politely: one request per refresh, a clear User-Agent and timeouts.
2. **Normalise** (`fitmap/model.py`). Every event becomes the same shape: `name, sport, tags, date, city, area, state, lat, lon, distances, url, organiser, source`.
3. **Locate** (`fitmap/geo.py`). It turns organisers' messy place names into map points:
   - `"Bengaluru"`, `"Bangalore"` → **Bengaluru** (one bubble, not two)
   - `"Delhi/NCR"` → Delhi · `"Calicut"` → Kozhikode · `"Leh, Ladakh"` → Leh
   - `"Gachibowli"`, `"Malad"` (neighbourhoods) → snapped to **Hyderabad**, **Mumbai**. The card still shows the area.
   - If the source names a state, the match must be in that state. So "Agara Village, Karnataka" can never land in Agra.
4. **Classify** (`fitmap/classify.py`). Readable rules turn names and distances into a sport and tags:
   - *marathon* = 42.2 km · *ultra* = over 42.2 km
   - *extreme* = 75 km+, or desert / altitude / 24h / "hell" races
   - *kids*, *night*, *women*, *community*, *IRONMAN*, *brevet*, …
5. **Merge and cache** (`fitmap/store.py`). The same event listed by two sources appears once. Results are saved to disk, so the app opens instantly and works offline with the last data.
6. **Draw** (`public/js/`). D3 draws India from GeoJSON:
   - `map.js`: states, bubbles, zoom and animation
   - `panel.js`: event cards
   - `data.js`: filters
   - `app.js`: wiring and the shareable `#hash`

### The map files (built once)

`tools/build_geo.py` turns the raw downloads in `raw/` into the small files the app uses:
- **States**: [geoBoundaries](https://www.geoboundaries.org/) India ADM1 (DataMeet, CC BY 2.5 IN). J&K and Ladakh are drawn as India officially shows them.
  - Simplified from 5 MB to 140 KB.
  - It also works out which states touch, so **no two neighbouring states share a colour** (graph colouring, 4 colours).
- **Places**: [GeoNames](https://www.geonames.org/) (CC BY 4.0). That's 7,247 towns, plus about 62,000 neighbourhood names mapped to their metro.

You only need to re-run it if you change the map:
`python tools/build_geo.py` (after re-downloading `raw/`, see the script header).

## Folder layout

```
FitMapIndia/
├─ run.bat, server.py          start here
├─ fitmap/                     backend (pure Python stdlib)
│  ├─ sources/                 one file per data source
│  ├─ geo.py, classify.py      place names → map points, names → sport/tags
│  ├─ model.py, store.py       event shape, fetch + cache + merge
├─ public/                     the web app (D3 vendored, no build step)
├─ data/                       cities.json, localities.json, curated-events.json, events-cache.json
├─ tools/build_geo.py          one-time map build
└─ raw/                        original downloads (not needed to run)
```

### The clubs directory

The 🤝 **Clubs** view merges three lists (`fitmap/clubs_directory.py`):

1. Every club in `data/club-calendars.json` (clubs with a public calendar feed).
2. `data/clubs.json`: clubs without a feed. Each entry has the club's name, city, sport and public page. Only links that were opened and checked are included. No personal names or phone numbers.
3. Every Audax India randonneuring club that organises brevets, found from the brevet calendar itself.

To add a club, add a line to `data/clubs.json`:

```json
{ "name": "Example Runners", "sport": "running", "city": "Chennai", "state": "Tamil Nadu",
  "url": "https://example.org/", "kind": "Running club (free weekend runs)" }
```

## Putting it online (free)

The live site is a static copy on **GitHub Pages**, rebuilt by **GitHub Actions** every 6 hours (`.github/workflows/publish.yml`):

1. `tools/build_static.py` fetches every source, exactly like the local server does.
2. It writes the page plus `data/events.json` into `_site/`.
3. If a source fails on a run, its events from the previously published site are kept.

4. It then checks the organiser pages of events in the next 60 days for registration status (below).

**Nothing to maintain.** The schedule runs on GitHub's servers whether or not your computer is on. GitHub pauses
scheduled workflows in repos with no activity for 60 days, so the workflow re-enables itself on every scheduled run.
The only thing that can need attention is a source changing its own page format: that source then shows a warning in
the sources drop-down and keeps its last good events until its adapter in `fitmap/sources/` is fixed.

### Registration status

No source lists whether registration is open, so `fitmap/regstatus.py` reads the event's own link: schema.org
`offers.availability` (SoldOut), a sales end date (`validThrough`) or a dated "Registration closes on …" line, and plain
"registrations closed / sold out" text when the event's name is nearby. It respects robots.txt, sends one request per
site at a time, and rechecks a page at most once a day (twice when the race is within two weeks). When the page isn't
clear, no badge is shown: an event without a badge is "not known", not "open". Hover a badge to see the exact reason.

In the online copy, the ⟳ button is hidden, because the data refreshes on its own schedule. To publish right away, open the repo's **Actions** tab → *Publish FitMap India* → **Run workflow**.

## Known gaps (honest list)

- **Swimming is still thin.** India's sea-swim organisers (OWAAF, Den Den Mangaluru, Chennai Swimathon) haven't announced 2027 dates. They'll appear when they list on Alpha Racing or a club calendar.
- **Many clubs only post on WhatsApp, Instagram or Facebook** (Chennai Cyclists, Tamil Nadu Cycling Club). Those can't be read automatically, but any calendar link they publish can be added.
- **About 1 in 10 events has no map pin.** Their place name is unknown (a stadium or an unnamed locality). They still appear in their state's list.
- **Licensing.** The Marathon India repo has no licence file. The public site credits it and links every race to its organiser. If its maintainers object, remove `marathonindia` from `fitmap/sources/__init__.py`.
- Dates come from organisers and aggregators and can change. Always confirm on the event page.
