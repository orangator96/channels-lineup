# Lineup Compiler: Tuning Pools, M3U Outputs & Multi-Collection Mapping

## Goal & Design Intent

Extend the existing channels lineup functionality which currently expresses the users guide configuration as a Collection in Channels so that it can
additionally produce m3u files that represent the guide. This will aloow the user to provide custom numbering in addition to the custom order that the 
Collection approach supports.

Channels DVR couples channel identity, hardware tuning, and Gracenote guide mapping to each source's native channel number (`GuideNumber`), preventing users from assigning custom channel numbers, leaving gaps between categories, or stacking channels across heterogeneous sources (e.g., OTA `10.1` + TVE `6002` + FAST feeds) under a single tunable number.

Meanwhile, Channels DVR's Custom M3U engine *does* decouple channel numbers (`channel-number`), guide identity (`tvc-guide-stationid`), and stream URLs—and enforces concurrency (`Stream Limit`) and failover strictly at the **Source** level.

**Design Intent:**
1. **Let Channels DVR own runtime tuning & failover:** `channels-lineup` acts purely as a stateless manifest compiler and never proxies video bytes or tracks active tuner sessions. Each independent concurrency boundary (**Tuning Pool**) is emitted as its own `.m3u` endpoint (`/m3u/<slug>.m3u`) with matching channel numbers across pools so Channels DVR enforces exact per-pool `Stream Limit`s and failover natively.
2. **Preserve Channels DVR's native strengths on ingestion:** HDHomeRun and TVE sources stay on Channels DVR (so Channels continues providing Gracenote OTA mapping, tuner sharing, and TVE authentication) and are ingested via Channels' MPEG-TS device loopback URLs (`stream.mpg`), while external M3U feeds (FastChannels, PrismCast, etc.) are ingested directly via conditional polling.
3. **One unified board, two optional outputs:** A single canonical channel graph compiles both **Pool M3U playlists** (with block-spaced + pinned channel numbers) and **Channels DVR Collections** (`0..N` many-to-many group mappings) with no mode toggles.

---

## Architecture & Data Flow

```
browser ─ src/ui.html ── runs ── src/engine.js ──┐                       ┌── Channels DVR (:8089)
                │                                 │ io (page): /local/…, ├── External M3U URLs (FastChannels…)
                └── HTTP ── server.js ── runs ── src/engine.js ── io (Node: src/dvr_io.js) ──┘
                              │  serves GET /m3u/<slug>.m3u (from in-memory compiled Lineup)
                              │  DATA_DIR: channels_layout.json, lineup_state.json, feed_cache.json, backups/, logos/
```

- **Shared Engine (`src/engine.js`):** Remains host-agnostic (`Engine` global in browser, CommonJS in Node). External M3U feeds are fetched via `io.text(url)`—routed through `/local/fetch?url=` in the browser and `src/dvr_io.js` in Node.
- **Passive M3U Serving (`server.js`):** `GET /m3u/<slug>.m3u` (and `GET /m3u/<slug>-2.m3u` when `tier2Spillover` is enabled) is always active, rendering from the server's current compiled `Lineup` in memory.

---

## Pipeline: Input Feeds → Tuning Pools → Canonical Channels → Outputs

### 1. Input Feeds
Normalized into `Snapshot.ch` during `Snapshot.load(L)`:

* **Channels DVR Devices (Event-Driven via `/dvr/events/subscribe`):**
  * Read from `GET /devices` and `GET /devices/<id>/channels`.
  * Loopback `streamUrl` attached to each channel across all Channels DVR devices:
    `http://<dvrHost>/devices/<deviceId>/channels/<GuideNumber>/stream.mpg`
  * Output `M3U-*` devices on Channels DVR whose source URL points to `channels-lineup`'s `/m3u/<slug>.m3u` routes are skipped during `Snapshot.load()` and ignored in `server.js`'s DVR event listener to prevent sync loops.

* **External M3U Feeds (`L.externalFeeds` — Conditional HTTP Polling):**
  * Configured with `{ id, name, url, poolId, pollMinutes, enabled }`.
  * `parseM3u(text)` captures `#EXTINF` attributes **and** the stream URL on the following line (`streamUrl`).
  * Synthesizes virtual devices (`DeviceID: "ext:" + feed.id`) and channel UIDs (`ext:<feedId>|<channel-id>`).
  * `server.js` polls enabled external feeds on `pollMinutes` using `If-None-Match` / `If-Modified-Since` plus a `sha1` body hash check (persisted in `feed_cache.json`). When a feed's body hash changes, `server.js` queues `runUpdate()` using the existing `EVENT_DELAY` / `EVENT_MIN_GAP` debouncer.

### 2. Tuning Pools (`L.pools`)
A **Pool** represents an independent concurrency/tuner boundary.

* **Properties:** `{ id, slug, name, streamLimit, feedOrder }` where array order in `L.pools` defines global Pool Priority.
* **Stream Format Rule:** Pools backed purely by Channels DVR `.mpg` loopbacks use **`MPEG-TS`**; Pools containing external `.m3u8` feeds (`ext:*`) use **`HLS`**.
* **Feed Assignment:** `L.devicePool[deviceId] = poolId` maps any DVR device (`131A2B3C`, `TVE-Provider`) or external feed (`ext:fastchannels`) to a Pool. Intra-pool priority follows `pool.feedOrder`.
* Any active unmapped `deviceId` (not in `L.excludedSources`) resolves to an implicit single-device pool derived from `deviceId`.

### 3. Canonical Channels & Stacking (`analyzeDups`)
`analyzeDups()` collapses duplicate streams onto one **Canonical Channel** card:

* **Matching Precedence:**
  1. Manual pairings in `L.merges` (`secondaryUid -> canonicalUid`), unless listed in `L.notDup`.
  2. Automatic union-find (`st:` Gracenote `gnId` → `tv:` `tvg-id` → `nm:` normalized name confirmed by `guideAgree()`).
* **Pool Stack (`card.poolStack`):**
  * Matched streams are grouped by `poolId` and ordered globally by `L.pools`.
  * Within each Pool, streams are ordered by:
    1. Per-card override (`L.poolStreamOrder[canonicalUid][poolId]`).
    2. Pool feed order (`pool.feedOrder`).
    3. `betterKey(c, prio)` (`favorite`, `hd`, `numVal(number)`).
* **Metadata Inheritance:** Every stream emitted for a Canonical Card inherits the card's computed M3U `channelNumber`, display name, logo, and canonical `gnId(canonical)` (`tvc-guide-stationid`).
* **`EXCLUDED`:** Channels in `EXCLUDED` are omitted from all Collections and all `/m3u/<slug>.m3u` outputs.

### 4. Block + Pin M3U Numbering (`computeNumbers()`)
Channel numbers apply to M3U outputs; Collections always follow board order.

1. Collect explicit overrides from `L.pins` (`canonicalUid -> number`).
2. Walk `L.groups` in board order (plus `UNSORTED` at `unsortedIndex(L)` if it has a `startNumber`):
   * If `group.startNumber` is set (`>= 1`), set `cursor = group.startNumber`.
   * Otherwise, continue incrementing from `cursor` if active, or keep original upstream numbers (`hasCustomNumber = false`) if no `startNumber` has been set yet.
3. For each canonical `uid` in `L.members[gid]`:
   * If `uid` is in `L.pins`, assign `L.pins[uid]` (`hasCustomNumber = true`), and if `L.pins[uid] >= cursor`, set `cursor = L.pins[uid] + 1`.
   * Otherwise, if `cursor` is active, advance `cursor` past any numbers reserved in `L.pins`, assign `cursor` (`hasCustomNumber = true`), and increment `cursor++`.

---

## Data (`channels_layout.json`)

```jsonc
{
  "tier2Spillover": false,
  "pools": [
    { "id": "p_hdhr", "slug": "hdhr", "name": "HDHomeRun Prime", "streamLimit": 3, "feedOrder": ["131A2B3C"] },
    { "id": "p_tve",  "slug": "tve",  "name": "TV Everywhere",   "streamLimit": 0, "feedOrder": ["TVE-Provider"] },
    { "id": "p_fast", "slug": "fast", "name": "FAST Channels",   "streamLimit": 0, "feedOrder": ["ext:fastchannels"] }
  ],
  "devicePool": {
    "131A2B3C": "p_hdhr",
    "TVE-Provider": "p_tve",
    "ext:fastchannels": "p_fast"
  },
  "externalFeeds": [
    { "id": "fastchannels", "name": "FastChannels", "url": "http://192.168.1.50:8192/feeds/all/m3u", "poolId": "p_fast", "pollMinutes": 15, "enabled": true }
  ],
  "collections": [
    { "slug": "all-channels", "name": "All Channels" },
    { "slug": "sports", "name": "Sports" }
  ],
  "groups": [
    { "id": "g1", "name": "Local Stations", "color": "#4f8cff", "startNumber": 100, "collections": ["all-channels"] },
    { "id": "g3", "name": "Sports",         "color": "#f5a524", "startNumber": 300, "collections": ["all-channels", "sports"] }
  ],
  "pins": { "131A2B3C|10.1": 10 },
  "merges": { "TVE-Provider|6002": "131A2B3C|10.1" },
  "poolStreamOrder": {
    "ext:fastchannels|cbs-news": { "p_fast": ["ext:samsung|cbsn", "ext:tubi|cbsn"] }
  },
  "lastSavedM3u": { "hdhr": "a94a8fe5ccb19ba61c4c0873d391e987982fbbd3" }
}
```

*(Legacy `collection` and `groups[].saveTo` fields normalize into `collections` and `groups[].collections` on load.)*

---

## Server Endpoints & Channels DVR Sync

| Endpoint | Purpose |
|---|---|
| `GET /m3u/<slug>.m3u` | Serves compiled `#EXTM3U` playlist for Pool `<slug>` (`streams[0]` per canonical card in that pool) |
| `GET /m3u/<slug>-2.m3u` | Serves Tier-2 backup `#EXTM3U` when `tier2Spillover` is enabled (`streams[1]` per canonical card) |
| `POST /local/m3u/register` | Registers a Pool's `/m3u/<slug>.m3u` URL as a Custom Channel source on Channels DVR (`POST /providers/m3u/sources`), using `MPEG-TS` for DVR loopback pools and `HLS` for pools containing external feeds |
| `POST /local/clients/hide-sources` | Updates Channels DVR Server Side Settings (`/settings`) to hide mirrored native `DeviceID`s on Apple clients |

### Sync Behavior (`save()` and `runUpdate()`)
1. **M3U Sync (`saveM3Us()`):**
   * Renders all Pool M3Us and computes `sha1(text)` per `<slug>`.
   * Checks `GET /devices` on Channels DVR for any Custom Channel sources matching `/m3u/<slug>.m3u`.
   * For any registered `<slug>` whose hash differs from `L.lastSavedM3u[slug]`, sends `PUT /dvr/lineups/${deviceId}` and updates `L.lastSavedM3u[slug]`.
2. **Collection Sync (`saveCollections()`):**
   * For each target in `L.collections`, collects all groups (and `UNSORTED` if mapped) whose `collections` array includes `slug` in board order, emitting each canonical card's top overall stream (`card.poolStack[0].streams[0]`).
   * If `L.collections` is empty, `saveCollections()` exits cleanly with no warnings.

---

## UI (`src/ui.html`)

### 1. `Sources…` Dialog (`Inputs → Tuning Pools → Outputs`)
* **Input Feeds:** Lists Channels DVR devices (`HDHR`, `TVE`) and external M3U feeds (`URL`, `pollMinutes`). Each feed has a Pool selector (`+ New Pool`) and drag-to-order intra-pool priority.
* **Tuning Pools & Output M3Us:** Lists Pools in global priority order (drag to reorder) with `Stream Limit` hint, stream format indicator (`MPEG-TS` vs. `HLS`), copyable `http://<host>:8189/m3u/<slug>.m3u` URL, DVR registration status badge, and one-click registration (`POST /local/m3u/register`).
* **Client Cleanup:** Button calling `POST /local/clients/hide-sources` to hide mirrored native `DeviceID`s via Server Side Settings for Apple clients, alongside a note for manual toggling on Android TV / Fire TV.
* **Target Collections:** Add, create, or remove target Channels DVR Collections (`L.collections`).

### 2. Board & Group Headers
* **Group Headers:** Optional `Start # (M3U)` numeric input and multi-select `Collections` picker (`0..N`).
* **Channel Cards:**
  * Displays `assignedNumber ← upstreamNumber` (with pin icon when in `L.pins`) when `hasCustomNumber` is true; otherwise displays upstream number.
  * Displays read-only pool stack summary (e.g., `HDHR · TVE · FAST`).
  * Drag-to-merge / **Merge with…** writes to `L.merges` and displays a non-blocking warning if both cards belong only to the same Pool.

### 3. Channel Detail Card (Click on Channel)
* Displays channel metadata, Gracenote Station ID, and editable **Pinned M3U Number** (`L.pins`).
* Lists **Tuning Pools** in fixed global Pool Priority order; Pools with 2+ streams show reorderable stream rows (`L.poolStreamOrder`) and **Unmerge** buttons on manually paired streams.
