# Channels Lineup — Design Notes

Status as of 2026-12-02. Pick-up notes for continuing this project.

## Goal

**Short term (built):** group Channels DVR channels by type (Locals, News, Sports, …), order the groups and
the channels inside them, and write the result as one ordered **"All Channels"** channel collection.

**Longer term (designed, not built):** run as a Docker container that periodically finds new channels, files
them using per-group rules, saves the collection, and flags what it did for review in the UI. Possibly manage
a family of collections (one per group) as a better editor than Channels' own collections UI.

## Current implementation

Single file: `channels_lineup.py` (Python 3 standard library only), built by `build.py` from
`src/server_template.py` + `src/updater.py` + `src/ui.html`.

```
python3 channels_lineup.py <DVR_IP[:port]> [--port 8189] [--host 127.0.0.1] [--no-browser]
```

- The Python server serves the web UI (HTML/JS embedded in the file) and **proxies** the UI's API calls to the
  DVR, which avoids browser CORS / mixed-content limits.
- Layout is persisted next to the script in `channels_layout.json`.
- Nothing changes on the DVR until the user clicks **Save to DVR** (or **New…** to create a collection).
- **All grouping/categorization logic currently lives in the browser JavaScript.** Moving it to Python is the
  first step of the roadmap.

### Server endpoints (local)

| Endpoint | Purpose |
|---|---|
| `GET /` | the UI |
| `/devices*`, `/dvr/collections/channels*` | pass-through proxy to the DVR |
| `GET /local/config` | DVR address |
| `GET/PUT /local/layout` | read/write `channels_layout.json` (atomic write) |
| `GET /local/m3u/<DeviceID>` | find & parse the playlist behind an M3U source |
| `GET /local/fetch-m3u?url=` | fetch & parse any M3U URL (category playlist, e.g. FastChannels feed) |
| `POST /local/parse-m3u` | parse uploaded M3U text |
| `GET /local/guide-profile[?refresh=1]` | per-channel category airtime from 24h of guide data (cached 1h) |

## Channels DVR API used

Undocumented API; learned from the open-source
[channels-dvr-collection-manager](https://github.com/CurtisFeatures/channels-dvr-collection-manager)
and Channels community forum posts.

| Call | Use | Confidence |
|---|---|---|
| `GET /devices` | list sources (`DeviceID`, `FriendlyName`, `Provider`, …) | confirmed by other tools |
| `GET /devices/{DeviceID}/channels` | channels per source (`ID`, `GuideNumber`, `GuideName`, `CallSign`, `Logo`, `Hidden`, `Station`, …) | confirmed by other tools |
| `GET /dvr/collections/channels` | list collections (`slug`, `name`, `items`) | confirmed by other tools |
| `GET/PUT /dvr/collections/channels/{slug}` | read / replace a collection (PUT the whole object with new `items`) | confirmed by other tools |
| `POST /dvr/collections/channels/new` `{"name":…}` | create; returns object with `slug` | confirmed by other tools |
| `GET /providers/m3u/sources/{name}` | M3U source config (pasted text or URL) | **assumed** — DELETE on this path is confirmed; GET shape unknown, parsed defensively |
| `GET /devices/{DeviceID}/channels.m3u` | DVR's M3U export (fallback) | likely |
| `GET /devices/ANY/guide/xmltv?duration=` | guide data (XMLTV) | exists; one report of a 10,000-programme cap |
| `GET /devices/ANY/guide?duration=` | guide data (JSON), fallback | exists; shape parsed defensively |
| `GET /tms/stations/{query}` | Gracenote station search — returns type/name/callSign/stationId/logo, **no genre** | not used |

### Collection `items` format

Per forum reports: **HDHomeRun channels are stored by `GuideNumber`** (e.g. `7.1`), **TVE/M3U by channel `ID`**.
The sorter follows that, and for channels already in a collection it reuses the exact item string the DVR stored.

## Data model (`channels_layout.json`)

```jsonc
{
  "groups": [{ "id": "g…", "name": "News", "color": "#…" }],   // ordered = order in the collection
  "members": { "<groupId>|__unsorted|__excluded": ["<uid>", …] }, // ordered channel lists
  "collection": "<slug>", "collectionName": "All Channels",      // target, by slug with name fallback
  "includeUnsorted": true,                                       // append Unsorted at end on save
  "autoNew": true,                                               // auto-file newly seen channels
  "refM3U": "<url>",                                             // optional category playlist (FastChannels feed)
  "known": ["<uid>", …],                                         // snapshot of channels at last load
  "knownInfo": { "<uid>": { "name", "number", "key", "hdhr", "logo", "source", "missing?", "reason?" } },
  "pendingNew": ["<uid>", …]                                     // flagged NEW until reviewed (moved / marked)
}
```

- **uid** = `"<DeviceID>|<ID or GuideNumber>"` — the same channel on two sources is two uids (shown with a `dup` badge).
- **key** = what is written to the collection (`GuideNumber` for HDHR, `ID` otherwise).
- Missing collection items with no matching channel use uid `"missing|<item>"`.

## Behaviour

### Save
Collection `items` = each group's channels in order, then Unsorted (if enabled). Excluded never saved.
Duplicate keys are de-duplicated. The PUT sends the fresh collection object with only `items` replaced.

### Collection identity
Remembered by **slug**, with **name** as fallback. If neither matches (renamed + slug changed, or deleted),
nothing is selected and Save is disabled with a warning — never silently picks another collection.

### New channels
The "truth" is the `known` snapshot from the last load (not the collection). On load:
new = on DVR but not in snapshot. First run marks nothing new. If **Auto-group new channels** is on, new
channels are filed using the categorization below (inserted in number order if the target group is
number-sorted, else appended); otherwise they go to Unsorted. All stay flagged **NEW** until moved or
**••• → Mark all new channels as reviewed**. Hidden-on-DVR new channels go to Excluded.

### Missing channels (mirrors Channels' own UI)
A known channel the DVR no longer lists stays **in place**, dimmed, badged **missing** (tooltip gives reason:
"no longer on the DVR", "source didn't load", "in this collection but not on the DVR"). Missing channels
**keep being saved**; they return to normal if the channel comes back. Removal is explicit
(••• → Remove missing channels…, per-group menu, or selection bar); takes effect on the DVR at next save.
A source whose channel fetch errors or returns zero channels is treated as offline: its channels are
marked missing rather than dropped.

### Categorization (Auto-group), first match wins
1. HDHomeRun source → **Locals**
2. The channel's own M3U entry: `group-title`, then `tvc-guide-genres/categories/tags`
   (multi-valued `A;B` → first part that maps; unmappable non-generic group → its own group;
   "as-is" mode uses the raw `group-title`)
3. **Category playlist** (e.g. FastChannels feed `/feeds/<name>/m3u/gracenote`): matched by
   `tvc-guide-stationid` ↔ channel `Station` (Gracenote ID), then by name; only labels channels with no group yet.
   Also, M3U sources on the DVR cross-label other sources' channels with the same Gracenote ID.
4. **Guide data (Gracenote)**: 24h of airings per channel; airtime per category/genre. ≥50% Movie or
   Sports → that; ≥50% Spanish-language titles → Spanish; otherwise top mapped type if ≥35%.
5. Channel name / call sign keyword rules (fallback).

Default groups: Locals, News, Sports, Entertainment, Movies, Kids & Family, Documentary & Learning,
Lifestyle, Classic TV, Music, Spanish, Religious.

## Verify against a real DVR (do this first)

Everything so far was tested only against a hand-written mock DVR (`mock_dvr.py`, ~60 lines, invented data
shaped like the API above). Check on the real server, using a **test collection**:

- [ ] HDHomeRun channels save/round-trip correctly by `GuideNumber`
- [ ] TVE / M3U channels save by `ID`; existing collections load with nothing wrongly "missing"
- [ ] `/local/m3u/<DeviceID>` finds playlists (check toast; browser console has `notes` on failure)
- [ ] Guide profile covers most channels (toolbar "Guide: N of M channels categorized"); watch for the
      XMLTV 10,000-programme cap — if hit, fetch the guide in smaller time windows
- [ ] Renaming a collection in Channels: does the slug change?
- [ ] FastChannels feed URL works as a category playlist

## Roadmap

1. **Validate** the current tool on the real DVR (checklist above).
2. **Rules engine in Python; server becomes the source of truth.** Each group gets an ordered list of
   conditions; first matching group wins. Condition types: source, M3U group/genre, category-playlist
   category, guide category + share threshold, Gracenote station ID, name regex, number range.
   Today's heuristics become the **default rules** for the default groups. Manually placed channels are
   **pinned** (rules only place new / unfiled channels). Keep the rule format general from day one
   (migrating saved layouts later is the expensive part); a crude editor (even JSON) is fine initially.
   The UI calls the server to evaluate rules so UI and background job can never disagree.
3. **Background job + Docker: done (2026-12-02),** see *Scheduled update* below.
4. **Later, as needed:** proper rule editor; distinguish "filed by your rule" vs "filed by built-in guess"
   badges; notifications (ntfy / Pushover / email); channels in multiple groups and **one collection per
   group** (rules make multi-membership natural), i.e. a general editor for families of collections.

## Considered and set aside: custom guide channel numbers

Collections store only references and order, never numbers. Channels' numbers come from sources, and only
custom (M3U) sources can be renumbered. The workaround — a generated "remap" M3U source that re-lists the
DVR's own channels (`/devices/ANY/channels/<n>/stream.mpg`) with new numbers per group — **duplicates every
channel**, because the original sources must stay active to supply the streams. A collection that uses only
the remap channels, with clients set to show only collections, would hide most of the duplication, but
duplicates still surface elsewhere (search, recording passes, All Channels) and the guide may need
re-mapping (delete & recreate guide database). Not worth it for now.

Also added since the first notes: per-group sort options (number, name A–Z/Z–A, source, call sign,
favorites first, HD first, my numbers, reverse); **Number rows** mode with user-typed positions stored in
`layout.ord` and **Sort by my numbers**; Top/Bottom for selections; **Sources…** to exclude whole sources
(`layout.excludedSources`: not saved, not auto-filed, not shown, positions kept).

## Dynamic sources (added 2026-12-02)

`layout.dynamicSources = { DeviceID: { group, sort, saveTo: "own"|"main", collSlug?, collName? } }`.
For channels that come and go (FastChannels live-event feeds). The source's channels are always kept in its
group (moving them elsewhere is refused, except to Excluded) and the group is re-sorted by `sort` on load.
They're never marked NEW and never become "missing": when one disappears it's dropped, and its key goes in
`layout.droppedKeys` so the old collection entry isn't resurrected as a missing stub. With `saveTo: "own"`
(default) the group is left out of the main collection and saved to its own collection (created on first save,
remembered by slug). Dynamic groups start collapsed (`group.collapsed`).

Other changes the same day: antenna detection is strict (8-hex DeviceID or an HDHomeRun Provider; any
`XXX-` prefixed DeviceID is never antenna). The earlier looser check could misfile every channel as Locals.
Each placement records a reason (`c.why`, shown in the tooltip). Duplicates = same Gracenote `Station` or same
normalized name across different sources. An empty source counts as offline only if it had channels last time.
"Pull order" moved to ••• as "Copy order from the selected collection".

## Duplicates (added 2026-12-02)

Duplicate sets are built with union-find over shared keys, strongest first: Gracenote `Station`, M3U `tvg-id`
(XMLTV guide id), normalized name; only sets spanning 2+ sources count. **Different Gracenote station IDs are
never merged**, whatever the name (e.g. two CBS affiliates). A channel with no station ID that matches several
different stations by name is ambiguous and isn't marked a duplicate. Missing, excluded-source and dynamic channels are ignored.
Keeper = user's choice (`layout.dupKeep`) else best by source priority (DVR `GET /settings`
`device.priority.<DeviceID>`; **a higher number = higher priority**, confirmed on a real DVR where the
preferred HDHomeRun was 12 and YouTube TV 11; sources without a stored value rank after, in `/devices` order), then
favorite, HD, lower number. Other copies go to Excluded and are recorded in `layout.dupMoved {uid: keeperUid}`;
the keeper takes the best spot already held by a copy. Auto-group and new-arrival filing resolve only the sets
they touch; ••• → Resolve duplicates does all. `layout.notDup` lists channels the user said aren't duplicates.
The server proxies `/settings` **GET only** (405 otherwise).

## Group destinations and managed collections (added 2026-12-02)

`group.saveTo`: `"main"` (default) | `"own"` | `"both"`; separate collection tracked as `group.collSlug/collName`.
On load and before every save, `reconcileManaged()` compares against the DVR: same slug → OK (name refreshed);
slug gone but exactly one collection with the remembered name → relink; otherwise `collState = "deleted"`:
**deleted in Channels is treated as intentional** — not written, group flagged, user picks Recreate or Stop.
`layout.lastSaved[slug]` stores the items last written; a differing collection is shown as "edited in Channels"
in the save confirmation (button becomes "Overwrite and save"). First save of a separate collection reuses a
single existing collection with the same name (`adopt`, flagged in the confirmation) instead of creating a
duplicate name. The sorter never deletes collections. Dynamic sources no longer carry save settings; their new
groups default to `saveTo: "own"` (old layouts are migrated).

## Antenna channels, group identity, review (added 2026-12-02)

Antenna: `.1`/whole-number channels and Affiliate-field network matches → Locals; subchannels use name rules
first (skipping the generic Entertainment rule, which contains network names), then a network-name match →
Locals, then guide data, then Locals as fallback. Rule types map to groups by id (`layout.typeGroups`), so
renaming a group doesn't break filing; new layouts call the Locals group "Local Stations".
Rows use a custom hover card (pointer-events: none, next to the cursor) instead of native tooltips.
**Needs review** = new (`pendingNew`) + duplicate sets with no decision (`dupKeep`) + missing not acknowledged
(`missingAck`); toolbar chip filters to them; "Reviewed" clears for the selection.

## Channels' own "Automatic Channels" (smart collections): not supported, by choice

Channels collections can carry their own automatic rules (channels added below the manual list based on what's
airing). The sorter preserves them, because every save PUTs the collection's full current object with only
`items` replaced, but it doesn't display or edit them: the field format is undocumented and no current user
needs it. If someone does, a read-only "has automatic channels" indicator would be the safe first step.
They're a different mechanism from the sorter's (planned) rules: Channels evaluates its rules live on the
clients; the sorter's rules decide membership at save time.

## Pinning and antenna affiliation (added 2026-12-02)

`layout.pinned`: uids placed by the user. Any manual move (drag, Move, Top/Bottom) pins, except moving to
Unsorted, which unpins ("let the rules decide"); re-file previews have a checkbox per channel and unticked ones
are pinned. Re-file this group, Re-file every channel and Auto-group skip pinned channels.
Antenna rule order: Affiliate field (raw `Affiliate`) is a broadcast network → Locals; Affiliate is a known
specialty network → its type; name/call-sign type rule (minus Entertainment); network name in name/call sign
(digits may follow: FOX28) → Locals; decisive guide data (≥55%) → that type; else Locals. The `.1` heuristic
was removed (real DVR: a FOX affiliate on a subchannel, a sports network on a .1). **Unverified:** whether the
DVR's channel objects actually include `Affiliate`; the info card shows it so this can be checked.

## Source priority and hidden channels (revised 2026-12-02)

Priority is now the **order of `/devices`**: on the real DVR it came back highest-priority first (HDHomeRun 12,
YouTube TV 11, then sources with no stored `device.priority.*` value), matching the web admin. Stored values
are shown for reference only. Duplicate keeper: your choice → else the one copy actually in the lineup (for
display/review) → else priority order; "Resolve duplicates" and auto-filing always use priority order.
**Hidden channels (`Hidden: true`) are treated as nonexistent**: skipped at load, never missing or duplicates;
collection items pointing at them are ignored (dropped on next save). The "Show hidden" toggle was removed.

## Stacks and confirm-first proposals (added 2026-12-02)

**Stacks** mirror Channels' "Stack Duplicates": mode `layout.stackBy` (user override) else a `/settings` key
matching /stack/ whose value mentions guide/program/number/channel (the global server-side client setting;
per-device overrides can't be seen), default "number". Number mode: same channel number on 2+ sources and not
two different Gracenote IDs. Guide mode: same Gracenote ID. Best copy = representative; others get `stackOf`,
are left out of duplicate detection and proposals, and `moveUids` moves them with their representative.
**Proposals:** pinning was removed. Auto-file Unsorted, Re-file group/all and Resolve duplicates build a list
of suggested moves with reasons; only ticked ones are applied. Unticked = `layout.declined[uid] = destination`,
shown unticked ("declined before") the next time the same destination is suggested. New arrivals are still
filed automatically from Unsorted; `fileLowerCopies` only ever moves the arriving copies.
"Copy order from the selected collection" was removed from the menu (code kept: `pullOrder`).

## Late changes (2026-12-02, ~2:30am)

- Filters are one area: search, Show: sources (multi-select view filter), Status (review/new/dup/missing/
  stacked), Clear; a filter bar shows counts and context actions. "Sources…" (what's saved) is a header button.
- Guide data is shared per Gracenote station: every copy uses the most complete listing (the DVR's XMLTV
  export can be cut short on big lineups, which made same-station copies disagree).
- Logos: fetched through `/local/img` (same-origin, so they can be analyzed); failures aren't cached and fall
  back to the direct URL; transparent padding is zoomed away; dark logos get `invert + hue-rotate` instead of a
  light box. Status/load messages live in the panel behind the header connection indicator.

## Release prep (2026-12-02)

- Requests that change anything are refused when the browser's `Origin` isn't the app's own page (requests
  without an Origin, i.e. scripts, are allowed). No Host-header check: it would break reverse proxies and custom names.
- `Lineup.write` keeps a collection's previous items in `data/backups/<slug>.json` (last 10) before overwriting;
  `/local/engine/versions` and `restore` (restore backs up the current items first and leaves `lastSaved` alone,
  so the collection counts as changed in Channels).
- DVR address: the app's choice (`lineup_state.json` → `dvr`) beats the command line and `CHANNELS_DVR`. There is no
  built-in default: with none set, DVR routes answer 409 `needsDvr`, the scheduler idles, and the page shows a setup screen. A connection failure is explained by `reach_detail()`
  (what the name resolves to inside the server and what each address did) and logged to stderr;
  `/local/dvr` POST tests, PUT switches (snapshot and guide cache reset).
- `APP_VERSION` in `src/server_template.py`; a `v*` tag must match it (CI). Images get `LINEUP_BUILD_REF/COMMIT/BUILT`
  build args; a git checkout is asked with `git`; `/local/config` → `build`, shown in About.
- `/local/diagnostics`: plain text without addresses, source names or channel names.
- CI: `build.py --check`, runs on Python 3.8, `tests/lint.sh`, `tests/run_all.sh` (all Playwright tests against the mock DVR), then the image.

## Docs and in-app help (2026-12-02)

- `README.md`: what it is, installing (Portainer / Docker / script), configuration, updating, development.
- `docs/USER_GUIDE.md`: using it. `build.py` embeds it in `channels_lineup.py`; the server returns it at
  `/local/help` and the page renders it in the Help panel (**?** in the toolbar), above any open dialog.
- Context links (`data-help="slug"` / `helpLink("slug")`) point at guide headings (GitHub-style slugs). The build
  fails if one names a heading that doesn't exist; `tests/help_ui.py` opens each.
- Rule: a change to a feature updates its User Guide section in the same commit.

## Rules (2026-12-02)

The built-in categories are just default rules, stored in the layout like any rule you add.
`layout.rules` is one ordered list; each rule belongs to a group:

| kind | matches | stage |
|---|---|---|
| `custom` | `when: all/any` of conditions: name/call sign contains, source is, playlist group/genre contains, guide category share ≥ %, Gracenote ID is, number between, antenna yes/no, affiliate contains, HD | 1: first, before everything |
| `networks` | antenna channel's affiliate (then its name) is a broadcast network | 2: antenna |
| `names` | channel name / call sign (word, prefix, contains or exact terms) | antenna stage (unless `antenna: false`) and the last stage |
| `playlist` | M3U group-title / tvc-guide-genres | 3: non-antenna with a playlist group |
| `guide` | Gracenote guide categories (share of the next 24h; `outright` rules win at ≥ 50%) | antenna (≥ 55%) and 4 |
| `language` | guide language (es ≥ 50%) | 4 |
| `categories` | the DVR's own channel categories | 5 |

Within a kind, list order decides (first match). Seeded rules keep the built-in tables' order exactly (the
compiled regexes are asserted identical), so filing is unchanged until you edit. `layout.antennaGroup` takes
antenna channels nothing else matched; `layout.playlistGroups` (default on) makes an unmapped playlist group
its own group. Seeded rules carry `default: "<kind>:<type>"`; an unedited one follows later improvements to the
defaults automatically, an edited one is yours (the editor notes a newer default exists); a group's ⋯ → Rules…
can restore its defaults. Deleting a group deletes its rules. Terms are plain text (escaped) or `/regex/`.
Editing rules shows the usual switch list of moves for channels whose destination changed.

## Server engine (2026-12-02)

The decisions live only on the server (`src/updater.py`); the page shows them and does plain editing
(drag, select, rename, reorder groups, number rows, move with stacked copies following).
- `Snapshot`: channels from the DVR + playlist groups + category playlist + guide data + each channel's
  guess (`guess`, `guessAsIs`), cached in memory, rebuilt on page load / Reload / each scheduled run.
- `analyze_dups()`: stacks and duplicate sets; the page calls `/local/engine/analyze` when its inputs change.
- `Lineup(snapshot, layout)`: everything that changes the layout by rule: `open` (reconcile new/missing,
  managed collections, match the collection's items), `file_new`, `propose`/`apply`, `keep_copy`,
  `file_selected`, `sort_list`, `plan`/`write` (save). The page calls `/local/engine/<op>`: it flushes its
  pending layout write first, the server reads the layout file, changes it, writes it back (rev + 1) and
  returns it; the page adopts it. The scheduled update runs the same `open` → `file_new` → plan/write.
- The built-in tables (`TYPE_RULES`, `GENRE_RULES`, `GUIDE_RULES`, `NETWORK_RE`…) are only the seed for the
  default rules (`src/rules.py`); filing reads `layout.rules`. Ops: `rules` / `rules-preview` {gid, rules, settings}
  (preview doesn't write; both return the moves the change implies) and `rule-defaults` {gid}.
- A deleted group's rules go with it, so a category whose group you deleted no longer recreates that group.

## Scheduled update (added 2026-12-02)

`src/updater.py` is a Python port of the page's load path for changed channels: `reconcile()` (new → Unsorted,
ended dynamic channels dropped into `droppedKeys`, hidden = nonexistent) → `enforceDynamic()` → `placeNewArrivals()`
(`guessType2`, number-order insertion) → `fileLowerCopies()` (`markStacks`/`markDuplicates`) → save
(`buildItems`/`groupItems`, item strings kept as the main collection already has them, like `matchCollection`).
The rule tables (`TYPE_RULES`, `GENRE_RULES`, `GUIDE_RULES`, `GUIDE_SKIP`, `NETWORK_RE`, `PALETTE`) are parsed
out of the page's script at startup, so the two can't drift; `tests/parity.py` checks every channel's type *and
reason* against the page, `tests/e2e.py` checks the job's layout equals the page's for the same arrivals.
Missing-channel marking is left to the page (the job never adds `missing` flags or drops non-dynamic channels).

Safety: skip the run if a non-excluded source fails/empties; skip if the layout has no `known` snapshot (page never
opened); per collection, write only if `lastSaved[slug]` exists and equals the DVR's current items (else "edited in
Channels") and the new items differ; never create or recreate collections; no DVR writes while
`layout.unsaved` (the page persists `S.dirty` there; it also restores it on reload). Layout writes carry
`rev`; the server refuses a page PUT with a stale `rev` (409 → page reloads); the job commits only if `rev` is
unchanged since it read the layout, under `_layout_lock`.

Schedule: `lineup_state.json` in the data dir (`every` minutes set in the app; `history` of the last 50 runs).
Default 60 min (`UPDATE_EVERY` overrides the default; the app's choice overrides both; first check 2 min
after start). Reasoning: Channels re-reads M3U playlists daily by default (per-source refresh can be more
often) and guide data daily; an hourly check is cheap and writes nothing when nothing changed.
Endpoints: `GET /local/update` (status), `POST` (run now; 409 if running), `PUT {every}` (null = default).
The page polls status every 30 s and reloads when the layout `rev` moved (not while a dialog/drag is open).
Env vars: `CHANNELS_DVR`, `UPDATE_EVERY`, `PORT`, `DATA_DIR`, `HOST`, `NO_BROWSER` (`env()` also accepts the old `LINEUP_` / `SORTER_` prefixes). No TZ: the page shows times in the browser's zone; server-side times are UTC.

## Future idea: auto-generated smart collections

**Goal:** the recommended setup is the sorter's grouped **All Channels** (stable browsing) plus a few Channels
"smart" collections (automatic channels by what's airing now: Sports, Movies, News…). Channels' genre/keyword
lists are overwhelming, so the sorter would propose a good set automatically.

**How:** the sorter already reads 24h of guide data per channel (`/local/guide-profile`: airtime per Gracenote
category/genre). Roll Gracenote's many genres up into a handful of topics (e.g. Sports = Sports event + Sports
non-event + every sport genre), skip topics your lineup barely airs, and show a proposal with checkboxes and
airtime stats ("Sports: 40 channels, 18% of airtime"). Create only the ticked ones (`POST
/dvr/collections/channels/new` + PUT with the automatic rules); create one first so the user can check it in
Channels before making the rest.

**Blocker:** the automatic-rules fields on a collection are undocumented. Step 1: create a throwaway "Smart test"
collection in Channels' web admin with two or three automatic rules (a genre or two, a keyword), then read it via
`http://localhost:8189/dvr/collections/channels` to learn the field names and value format.

**Related:** with smart collections covering "what's on", the per-group "separate collection" option is mostly
needed only for dynamic sources (live events).

## Open questions

- What should "something sensible" be for the background job by default: notify only, file-but-don't-save,
  file-and-save, or save only confident placements?
- Does Channels accept/display duplicate entries in one collection? (Relevant only if a channel should
  appear in two groups of the single All Channels list — per-group collections avoid the question.)
- Should `/devices/ANY/channels` replace per-source fetches? Only if it labels each channel's source and
  keeps cross-source duplicates; per-source is the safe default.
