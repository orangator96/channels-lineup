# Changelog

## Unreleased

- Changes on the DVR are picked up again as they happen. Channels DVR sends its events as bare lines of JSON, not as
  server-sent events' `data:` lines, so the app dropped them all and relied on its scheduled updates. It reads both
  forms now.
- Changing how a source is used (Include, Include as dynamic, Exclude) now asks first when the source already has
  channels on your board, and says what will happen: which groups its channels move out of and into, and that ended
  events marked missing are forgotten when it becomes dynamic.
- Each CI run publishes a test report (every test, what it covers, how many checks it makes), and release notes link
  to it. The README has a new section, *How it's tested*.
- Sturdier with odd data: the DVR's event stream is read correctly when messages are split, span several lines, end
  lines with a bare carriage return or arrive with garbage; playlists with single-quoted attributes are read.
- Rules with conditions: text conditions (name, playlist group, DVR category, affiliate) can match by **contains**,
  **has the word**, **starts with**, **is exactly**, **matches** (simple `*` and `?` patterns) or **matches regex**.
  Any condition can be switched to **not**. Existing rules keep matching as before (contains).
- Default rules tidied so each well-known network has one home: Bravo, Lifetime, E!, AMC, IFC, Sundance, MTV and
  ID are Entertainment; Hallmark is Movies; Discovery Family is Kids & Family; Spanish-language networks (ESPN
  Deportes, CNN en Español, TUDN…) are Spanish. Names with accents match without them. Rules you've edited keep
  your version.
- The app and its guide now point to the right place to show a collection in the Channels apps: the DVR's web admin,
  Settings → Clients → Channel Collections.
- Managed collections has a single Close button (it had Close and OK, which did the same thing).

## 0.1.0 (2026-12-05, first release)

- **A board for your lineup.** Every channel from every source sits in a column per group (Local Stations, News,
  Sports, …) and is saved in that order to a Channels DVR collection such as All Channels. Any group can also be
  saved as its own collection. Unsorted is a column like the others; Excluded is never saved.
- **Guided setup.** Finds the DVR on your network (or takes its address), then walks through sources (event feeds
  are suggested as dynamic, with the reason), where to save, which groups you want, and filing every channel. Each
  step has Back. Nothing is written to the DVR until you save.
- **Filing by rules.** The built-in categories are ordinary rules you can edit: well-known networks by name (TNT,
  ESPN, TCM…), channel names, playlist groups, Gracenote guide categories over the next 3 days, DVR categories,
  broadcast networks and guide language. Add your own rules with conditions. Every suggested move is shown first,
  with a switch. A channel's card shows what it's airing now and next.
- **Local stations** are recognized by their network from the DVR's station list, whether they come from an
  antenna or a TV Everywhere source.
- **Duplicates across sources** are matched by Gracenote ID, guide ID or name (name matches are checked against the
  guide), and resolved by the DVR's source priority. Channels' stacked duplicates are recognized.
- **Keeping up by itself.** When the DVR's channels change, the app updates about a minute and a half later: new
  channels are filed and flagged for review, missing ones are kept in place, event sources stay current, and
  changed collections are saved (a setting turns saving off). A daily check is the safety net, and **Update**
  runs one now. An open page says what changed.
- **Reviewing:** a Status filter (needs review, new, duplicates, missing, stacked) with bulk actions: mark the
  shown or all channels reviewed, remove all missing channels.
- **Working with channels:** drag and drop, a selection bar beside the selected rows (Move to, Auto-file, Exclude,
  top/bottom, Reviewed), per-group sorting, and ordering a group by typing position numbers.
- **Saving safely:** the Save dialog lists every collection it will write, each with a switch. Collections changed
  in Channels since the last save are flagged. The last 10 versions of each collection are kept, with Restore.
  Collections can be renamed from the app; it never deletes one.
- **Fast to open:** the board shows as soon as the channel lists arrive; playlists and guide data fill in behind it,
  with a note while they load.
- **Logos** from your sources, or from the guide when a source has none, cached by the app, with Refresh logos.
- Clear messages when the DVR can't be reached (what the address resolves to and what happened), an in-app User
  Guide, an About box with the running version, and diagnostics for bug reports.
- Docker image for amd64 and arm64 with a health check, or Node.js 20+ with no packages to install.

Thanks to @chance94 for a thorough code review and its fixes (#1).
