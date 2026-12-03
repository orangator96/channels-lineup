# Changelog

## 0.1.0 (first release)

- Board of groups (Local Stations, News, Sports, …) for every channel from every source, saved in order to a
  Channels DVR channel collection such as All Channels, and optionally each group to its own collection.
- First-run setup: find or enter the DVR, choose how each source is used (event feeds suggested as dynamic),
  choose where to save, then Auto-file. Nothing is written to the DVR until you save.
- Filing by rules: the built-in categories are default rules (channel names, playlist groups, Gracenote guide
  categories, DVR categories, broadcast networks, guide language) that you can edit, plus your own rules with
  conditions. Every move is shown first, with a switch. A group's ✎ edits its name, where it's saved and its rules.
- Local stations recognized by their network affiliation from the DVR's station list, on antenna or on a TV
  Everywhere source.
- Duplicates across sources resolved by the DVR's source priority; Channels' stacked duplicates recognized
  (`lineup.merge_mode`).
- New channels filed automatically and flagged for review; missing channels kept in place; event (dynamic)
  sources kept current in their own group.
- Automatic updates hourly by default, sooner when the DVR reports a change, and **Update Now**.
- Backups of every collection the app overwrites, with restore. Start over in Settings.
- Clear messages when the DVR can't be reached (what the address resolves to from the app and what happened).
- In-app User Guide, About box with the running version, diagnostics for bug reports, a log line per action.
- Docker image for amd64 and arm64; or Node.js 20+ with no packages to install.
