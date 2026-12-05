# Channels Lineup: design notes

How it works, for whoever works on it next. What it does for users is in [docs/USER_GUIDE.md](docs/USER_GUIDE.md);
installing is in the [README](README.md).

## Goal

Group and order a Channels DVR's channels (Local Stations, News, Sports, …) and keep one or more channel
collections in that order, including channels that arrive later, with a person confirming anything the rules
aren't sure of.

## Architecture

```
browser ─ src/ui.html ── runs ── src/engine.js ──┐                       ┌── Channels DVR (:8089)
                │                                 │ io (page): /local/…, ├── playlist URLs (FastChannels…)
                └── HTTP ── server.js ── runs ── src/engine.js ── io (Node: src/dvr_io.js) ──┘
                              │  DATA_DIR: channels_layout.json, lineup_state.json, backups/, logos/
```

- **One engine, two hosts.** `src/engine.js` holds every decision: rules, reading channels, playlists and guide
  data, duplicates and stacks, filing, sorting, the save plan, the scheduled update. It loads as a browser global
  (`Engine`) and as a Node module. It never touches the network itself: it's given an `io` object
  (`json`, `text`, `send`, and optionally `log`, `progress`, `m3u`, `guide`, `stations`).
- **The page** reads the DVR's channels into an engine `Snapshot` and shows the board as soon as the channel lists are
  in (`load(L, {deferExtras: true})`); playlists and station details follow (`snap.extras`), then guide data. It
  makes few requests at once, because a browser allows only about six connections to one server and the live-event
  stream holds one: slow reads must not starve the board and its logos. It keeps the layout, and runs layout operations
  locally (`Engine.layoutOp(snap, layout, op, body)`), so actions are immediate. It saves the layout to the server
  (`PUT /local/layout`, with a revision).
- **The server** (`server.js`, Node 20+, built-ins only) serves the page and engine, forwards the page's DVR calls,
  stores files, and runs the same engine for scheduled updates. Network-heavy reads the page needs (playlists,
  guide data, station affiliations) are done by the server and handed over parsed (`/local/m3u`, `/local/guide`,
  `/local/stations`), so they're cached once and don't flood the browser console with 404s.
- Nothing changes on the DVR until **Save to DVR** (or creating a collection), except scheduled updates, which
  only write where it's safe (below).

History: the logic began in the page, moved to a Python server (2026-12-02), then to this shared engine. The port
was checked operation by operation against the Python engine (31 operations, on a mock DVR, a 5,000-channel
synthetic one and a real layout: identical) before any behaviour changed; see commit 6875ea5 for the harness.

## Server endpoints

| Endpoint | Purpose |
|---|---|
| `GET /`, `/engine.js` | the page and the engine |
| `/dvr/collections/channels…` | forwarded to the DVR (GET, POST, PUT only); a PUT to a collection backs it up first |
| `GET /devices…`, `/settings`, `/providers/m3u/sources…` | forwarded, read-only (other methods get 405) |
| `GET /local/config` | DVR address and where it came from, version/build, container, host alias |
| `POST/PUT /local/dvr` | test / switch the DVR address (`{dvr}`; null = back to the default) |
| `GET /local/discover` | DVRs found: Bonjour (`_channels_dvr._tcp.local`), the container's host, localhost |
| `GET/PUT /local/layout` | the layout file; a PUT with a stale `rev` gets 409 |
| `GET /local/m3u?dev=` | a source's playlist; with `many=1` and several `dev`, all of them in one reply (read fresh every time) |
| `GET /local/stations?guide=1` | station affiliations and guide logos (cached 6 h); `guide=` also starts reading guide data |
| `GET /local/guide` | guide profiles (cached 1 h; a request while a read is under way shares it) |
| `GET /local/fetch?url=` | a playlist at another address (the page can't fetch other sites); http(s) only |
| `GET /local/img?u=` | a logo, same-origin (so the page can tell dark from light), cached on disk; image types only, size-capped, sent with `nosniff` and a sandbox CSP |
| `POST /local/logos/refresh` | clear the logo cache; bumps `logoGen` (in `/local/config`), which the page adds to logo URLs so browsers fetch again |
| `GET/POST/PUT /local/update` | schedule status; run now; set the interval |
| `GET /local/events` | server-sent events for open pages: `update` finished, `dvr` change seen, `reset` |
| `POST /local/engine/versions`, `/local/engine/restore` | collection backups; put one back |
| `POST /local/reset` | Start over (`{keepBackups}`) |
| `GET /local/diagnostics`, `/local/help` | bug-report summary (no addresses or names); the User Guide |

Changes (non-GET) are refused when the browser's `Origin` isn't the app's own page; requests without an Origin
(scripts) are allowed. No Host check, so reverse proxies and custom names work. Request bodies over 50 MB get 413.
Text replies over 4 KB are gzipped when the browser accepts it.
The Docker image's `HEALTHCHECK` polls `/local/config`.

## Channels DVR API used

Undocumented; learned from other tools, the Channels forum and the real DVR.

| Call | Use |
|---|---|
| `GET /devices` | sources, in priority order (highest first; this is the ranking) |
| `GET /devices/{id}/channels` | channels per source: `ID`, `GuideNumber`, `GuideName`, `CallSign`, `Logo`, `Hidden`, `Station`, `HD`, `Favorite` |
| `GET/PUT /dvr/collections/channels[/{slug}]`, `POST …/new` | collections; a PUT sends the whole object with `items` replaced |
| `GET /settings` | `device.priority.*` (shown for reference), `clients.settings.global.lineup.merge_mode` (stacking) |
| `GET /providers/m3u/sources/{name}`, `/devices/{id}/channels.m3u` | an M3U source's playlist (config, then the DVR's export) |
| `GET /devices/ANY/guide/xmltv?duration=259200` (JSON `/devices/ANY/guide` fallback) | 3 days of guide data (`GUIDE_HOURS`) |
| `GET /dvr/guide/stations` | every station in the DVR's lineups by Gracenote ID, with `affiliateCallSign` (CBS…) |
| `GET /dvr/events/subscribe` | live events (SSE / JSON lines: `Type`, `Name`, `Value`) |
| `GET /tms/stations/{callsign}` | Gracenote search by name (not used: `/dvr/guide/stations` covers it by ID) |

Collection `items`: antenna channels by `GuideNumber` (`7.1`), others by `ID`; an item already in the collection
keeps the exact string the DVR stored. A DVR that hasn't been signed in to redirects every call to `/welcome`:
reported as "isn't set up yet".

## Data

`channels_layout.json` (the layout; also what Export/Import moves):

```jsonc
{
  "groups": [{ "id", "name", "color", "saveTo": "main|own|both", "collSlug", "collName", "collState", "collapsed", "defaultType" }],
  "members": { "<groupId>|__unsorted|__excluded": ["<uid>", …] },  // ordered
  "collection": "<slug>", "collectionName": "…",                    // the main collection; none on first run
  "rules": [{ "id", "group", "kind", "mode", "terms", "conds", "when", "default", "edited", "hash", … }],
  "antennaGroup", "playlistGroups", "autoNew", "autoSave", "stackBy",
  "unsortedPlace": "start|<groupId>|null",                           // Unsorted's column: first, after a group, or last
  "dynamicSources": { "<DeviceID>": { "group", "groupName", "sort" } }, "excludedSources": [], "srcLabels": {},
  "known": [uid…], "knownInfo": { uid: { name, number, key, hdhr, logo, source, missing?, reason? } },
  "pendingNew": [], "missingAck": [], "dupKeep": [], "dupMoved": {}, "notDup": [], "declined": {},
  "droppedKeys": [], "lastSaved": { slug: [items] }, "ord": {}, "unsaved": false, "rev": 12
}
```

- **uid** = `<DeviceID>|<ID or GuideNumber>`; the same channel on two sources is two uids. `missing|<item>` is a
  collection entry that matches no channel; it belongs to the collection it came from and goes away when another
  collection is chosen.
- `lineup_state.json`: the DVR address chosen in the app, the update interval, the last 50 update records.
- `backups/<slug>.json`: the last 10 versions of each collection, taken before every overwrite.
- `logos/`: logos by hash of their address, with a small `.json` beside each (type, ETag, checked). Each is
  re-checked with the source once a day. `logo_gen.json`: when logos were last refreshed by hand.

## Behaviour

**First run** (no `known` snapshot): no collection is chosen; setup walks through Sources (event feeds suggested
as dynamic, with the reason), where to save (new or existing collection), which groups, then Auto-file. Each step
has Back. Save without a collection asks.

**Load / reconcile** (`Lineup.open`): channels not seen before go to Unsorted and are flagged NEW (not on the
first run); known channels that vanished stay in place marked missing (their source failing to load is
"source didn't load", not missing); ended channels of dynamic sources are dropped and their keys remembered in
`droppedKeys`; hidden-on-DVR channels don't exist. Then separate collections are checked (`reconcileManaged`:
relink a renamed one; a deleted one is flagged, never silently recreated) and the main collection's items are
matched (`matchCollection`). New arrivals are filed by the rules once guide data is in (`fileNew`).

**Filing** (`Rules.guess`), first match wins: your rules with conditions → antenna channels: the station's
network (DVR station list, then the channel's own affiliate field) → name rules for antenna → a network name
in the name → a main channel (x.1) or call-sign name → Local Stations (unless guide data says Sports/Movies
outright) → guide data ≥ 55% → the antenna group. Other channels: a local station carried by another source (its
Gracenote ID is in an over-the-air lineup) → Local Stations; a known network by its whole name (`channel` rules,
`chanName`) → playlist group/genre (labels that aren't categories, like HD or a label on every channel of a source,
are skipped; an unknown group becomes its own group) → guide data when one group has ≥ 50% of the window → DVR
categories → name rules → the guide's largest group (≥ 35%). The guide window is `GUIDE_HOURS` (3 days), so one
evening of films doesn't make a network a movie channel. Default rule kinds added later reach existing layouts once
(`seedsSeen`), so a default rule you deleted stays deleted. The defaults are seeded from tables in the engine and stored as ordinary rules;
unedited defaults follow improvements, edited ones are yours (`hash` detects a newer default).

**Proposals:** Auto-file, Re-file and Resolve duplicates list suggested moves with reasons; only ticked ones apply,
and unticked ones are remembered (`declined`) so they come back unticked.

**Duplicates and stacks** (`analyzeDups`): stacks mirror Channels' Stack Duplicates (by number unless two
different Gracenote IDs, or by Gracenote ID); the best copy represents the stack and the rest follow it. Duplicate
sets: union-find over Gracenote ID, tvg-id, normalized name, strongest first; different station IDs never merge.
Only all-digit `Station` values count as Gracenote IDs (`gnId`): Pluto, Samsung and others put their own IDs
there. A name-only match is dropped when the two guides disagree (`guideAgree` compares what airs when; no guide
data means no veto).
Keeper: your choice, else source priority, favorite, HD, lower number; other copies go to Excluded.

**Logos:** the channel's own `Logo`; failing that, the guide station's `preferredImage` (`logoFrom: "guide"`).

**Save** (`plan`/`write`): the main collection gets the groups saved to it in board order, with Unsorted at its
board position (`unsortedIndex`; always saved; Excluded never is);
each group saved separately gets its own collection (created on first save, or an existing one with that name
adopted). A collection changed in Channels since the last save is flagged ("Overwrite and save").

**Updates** (`runUpdate`, server): mainly event-driven. A DVR event other than `activities.*`, `jobs.*`, `programs.*`
and `guide.*` (none of which change the lineup; `jobs.updated` comes dozens of times a minute) queues an update
about 90 s later (`EVENT_DELAY`, so a burst becomes one update), and never sooner than 3 min after the last one
(`EVENT_MIN_GAP`); events are queued, never dropped, and a manual Update cancels the queued one. Open pages get a
`dvr` event with the time it will run. As a safety net there's also a schedule (daily by default: `UPDATE_EVERY`,
then the app's setting) and a check 2 minutes after start. Each event kind is logged the first time, and counted
(`eventStats` in the state file; shown in diagnostics): how many arrived, how many updates they started, and how
many of those found a change. That's the evidence for narrowing which kinds trigger an update.

An update reads a fresh snapshot (guide cache cleared), runs `open` and `fileNew`, then saves only collections that
were saved from the app before, unchanged in Channels since, with different items, and only if `autoSave` isn't
off. It skips everything if a source failed to load, the layout has unsaved changes, or the layout changed while
it ran (its commit checks `rev` under the server's layout lock). Open pages get an `update` event, show what
changed (unless it was their own Update), and reload the layout if it changed and you're not mid-edit.

## Settings

Env: `CHANNELS_DVR` (optional; the page asks otherwise), `UPDATE_EVERY`, `PORT` (8189), `DATA_DIR`, `HOST`
(`0.0.0.0` in Docker), `NO_BROWSER`, `NO_SETUP` (tests), `VERBOSE`; the `LINEUP_`/`SORTER_` prefixes still work.
Order for the DVR: the app's choice → the command line → `CHANNELS_DVR`. Version: `package.json`; a `v*` tag must
match (CI). Images get `LINEUP_BUILD_REF/COMMIT/BUILT`, shown in About. Server times are UTC; the page shows local.

## Tests

`tests/engine.test.js` (`node --test`): unit tests for the engine (rules, duplicates, save plan, parsing).
`tests/run_all.sh`: those, then every Playwright test against `src/mock_dvr.py` and the Node server (`NO_SETUP=1` except
`setup_flow.py`). `tests/lint.sh`: eslint (undefined names) on the page script, engine and server.
`tests/big_dvr.py` fakes a large DVR or rebuilds one from a layout file; `tests/load.py` times it.

## Considered and set aside

- **Custom channel numbers:** collections store references and order, never numbers; renumbering needs a
  generated "remap" M3U source that duplicates every channel. Not worth it.
- **Channels' own automatic (smart) collection rules:** preserved on save (the whole object is PUT back), not
  shown or edited; the format is undocumented.
- **Per-collection update schedules:** one global schedule; per-collection adds settings without a real need.
- **Gracenote's API directly:** needs a commercial key; the DVR's station list covers affiliations.

## Ideas

- **Suggested smart collections** (Sports, Movies, News by what's airing), built from the guide profiles. Blocked
  on learning the automatic-rules format: create one in Channels and read it back.
- Narrow the DVR-event trigger to the event kinds that mean "channels changed", once real logs show them.

## Open questions

- Does Channels accept duplicate entries in one collection? (Only matters for a channel in two groups of one list.)
- Should `/devices/ANY/channels` replace per-source reads? Only if it keeps each channel's source.
