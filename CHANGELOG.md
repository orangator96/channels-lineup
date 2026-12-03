# Changelog

## 0.1.0 (first release)

- Board of groups (Local Stations, News, Sports, …) for every channel from every source, saved in order to a
  Channels DVR channel collection such as All Channels, and optionally each group to its own collection.
- Filing by rules: the built-in categories are default rules (channel names, playlist groups, Gracenote guide
  categories, DVR categories, broadcast networks, guide language) that you can edit, plus your own rules with
  conditions. Every move is shown first, with a switch.
- Duplicates across sources resolved by the DVR's source priority; Channels' stacked duplicates recognized.
- New channels filed automatically and flagged for review; missing channels kept in place; event (dynamic)
  sources kept current in their own group.
- Automatic updates on a schedule (hourly by default) and **Update Now**.
- Backups: earlier versions of each collection the app overwrites, with restore.
- The DVR address is entered in the app the first time it opens (or set with `CHANNELS_DVR`); no built-in default. When it can't be reached, the message says what the address resolves to from the
  app's server and what happened with each address.
- In-app User Guide, About box with the running version, diagnostics for bug reports.
- DVR address settable in the app.
- Docker image for amd64 and arm64; Python 3.8+ with no other dependencies.
