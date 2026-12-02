# Channels Lineup: User Guide

This is the guide to using Channels Lineup once it's running. Installing it is covered in the
[README](../README.md). The same guide is in the app: click **?** in the header, or a **?** next to a feature.

## Getting started

1. **Back up your collections** (optional, but it takes one second):
   `curl -s http://<dvr>:8089/dvr/collections/channels > collections-backup.json`
2. **Open the app.** Every channel from every source starts in **Unsorted**. On the first visit the app takes
   a snapshot of your channels; later changes are measured against it.
3. **Click Auto-file in the Unsorted column.** You get a list of proposed moves ("CNN → News · name matches
   CNN"), each with a switch. Switch off anything you disagree with and apply.
4. **Fix and arrange.** Drag channels between groups, drag column headers to reorder groups (or use
   **Arrange groups**), and use a column's **⋯** menu to sort or rename it.
5. **Pick a collection to write to.** Try a test collection first: **New…**, name it, **Preview**, **Save to
   DVR**, then check it in the DVR's web admin (Live TV → Collections). When it looks right, choose your real
   collection and save.
6. **Leave it running.** From then on, new channels are filed and saved for you; they're flagged so you can
   check them (**Status ▾ → Needs review**).

## The screen

| Area | What's there |
|---|---|
| Header | Connection status (click for what was loaded: guide data, playlists, logos, problems) · **↻ Update Now** · the collection to save into · **New…** · **Sources…** · **Collections…** · **Preview** · **Save to DVR** |
| Toolbar | Filters: search (`/`), **Show** sources, **Status** (Needs review, New, Duplicates, Missing, Stacked). Then board tools: Jump to group, Arrange groups, **# Number Rows**, ⚙ Settings, ••• more |
| Board | One column per group, in saved order; **Unsorted** first, **Excluded** last (never saved) |

**Hidden channels** (hidden on the DVR) are ignored entirely: not shown, not saved, never duplicates.

## Moving and arranging channels

- Click to select, ⌘/Ctrl-click or Shift-click for several, then drag, or use the bar at the bottom.
- Right-click a channel for its actions.
- **# Number Rows** lets you type positions (10, 20, 30; decimals go between) and then **Sort by My Numbers**.
  This is easier than dragging in long lists.
- Drag a column header to move a group, or use **Arrange Groups** to reorder them in a compact list.
- A column's **⋯** menu sorts the group (by number, name, source and more), renames it, removes its missing
  channels, or deletes it (its channels go back to Unsorted).

## Filing and re-filing

Filing means putting channels in groups by the [rules](#rules). The app always shows you the moves first,
each with a switch; nothing moves until you apply.

- **Auto-file** (top of the Unsorted column) files everything in Unsorted.
- **Re-file this group…** (column ⋯) and **••• → Re-file every channel…** show proposed moves, each with a switch.
- A suggestion you switch off comes back switched off next time.
- **File these for me** (in the bar at the bottom, with channels selected) runs the rules on just those channels.
- Hover over a channel to see which rule put it where it is.

## Rules

Each group's **⋯ → Rules…** shows what sends channels there, and you can change all of it:

- **Word lists:** words in the channel's name or call sign, its playlist group or genre, its Gracenote guide
  categories, the DVR's own channel categories, broadcast networks (for antenna channels) or guide language.
  Match a word whole, as the start of a word, anywhere, or exactly. Type a word and press Enter; click × to remove one.
  A term written `/like this/` is a regular expression.
- **Rules with conditions** (all or any of them): name or call sign contains, source is, playlist group
  contains, guide airs at least N% of a category, DVR category contains, Gracenote ID is, channel number
  between, antenna channel, affiliate contains, HD. For example a "4K" group: *name contains 4K*; a "Pluto News"
  group: *source is Pluto* and *guide airs at least 50% News*.
- **Antenna channels that nothing else matches go here** (normally Local Stations).

**Which rule wins:** your own rules first (in board order), then the default rules, in this order: rules with
conditions, then for antenna channels the network and name rules and guide data, then playlist groups, guide
data, DVR categories, and finally channel names. A playlist group no rule recognizes becomes a group of its own
(turn that off in ⚙ Settings).

**Defaults are just rules.** Every group starts with the rules its category had built in. Edit them freely: an
edited default is marked *default, edited*. A default you haven't edited follows improvements in later versions.
**Restore defaults** in the dialog puts a group's original rules back, and keeps the rules you added. Deleting a
group deletes its rules.

**Nothing moves silently.** As you edit, the dialog shows how many channels the rules match and how many
would move. When you save, you get the usual list of moves with a switch for each: switch off anything that
should stay put (it's remembered). New channels are filed by your rules automatically and flagged for review.

## Duplicates and stacks

The same channel often comes from several sources (antenna, TV Everywhere, a playlist). The app finds copies by
Gracenote station ID, guide id and name. Channels with different station IDs are never duplicates, so two CBS
affiliates stay separate. The copy from your highest-priority source (the order on the DVR's sources page) is
kept and the others go to **Excluded**.

- Click a **dup** pill to compare the copies side by side: why they match, and each copy's logo, number,
  Gracenote ID, guide content and source priority.
- Choose **Keep this one** or **Not a duplicate**.
- **••• → Resolve duplicates by source priority…** decides them all, using the source order from your DVR's
  settings.
- Orange means undecided, green means decided, and a blue **×2** means Channels stacks the copies anyway.
- **Stacks:** when Channels' "Stack Duplicates" setting already merges copies into one guide entry, the app
  treats them as one channel (the blue ×2) and moves them together.

## Sources

- Set each source to **Include**, **Include as dynamic** (event channels) or **Exclude**, and give it a short label.
- **Show ▾** in the toolbar is only a view filter; it doesn't change what's saved.
- **Include as dynamic** is for event sources whose channels come and go (live games, events): they get their
  own group, kept sorted, and ended events are dropped instead of being marked missing.
- **Exclude** leaves a source out of everything the app saves.

## Saving to the DVR

Choose the collection to write in the header (or make one with **New…**), check it with **Preview**, then
**Save to DVR**. The confirmation lists every collection that will be written.

- **Where a group is saved** (column ⋯): main collection only (default), its own collection only, or both.
**Collections…** lists every collection the app writes and its state.
- The app replaces only a collection's channel list, never its name or other settings, and never deletes a collection.
- If a collection was changed in Channels since the app last saved it, the confirmation says so before you overwrite it.
- If a collection the app manages is deleted in Channels, the app stops saving to it and flags the group; use the
  group's ⋯ menu to recreate it or stop.
- **Unsorted** is saved at the end of the main collection (turn that off in ⚙ Settings); **Excluded** never is.

### Earlier versions

Each time the app saves over a collection it keeps what was there before (the last 10 versions per collection).
To go back, open **Collections…** (or **••• → Managed collections…**), then **Versions…** next to the collection,
and choose **Restore**. What's on the DVR at that moment is kept as a version too, so a restore can itself be undone.

A restored collection counts as *changed in Channels*. Automatic updates leave it alone, and the next **Save to DVR**
asks before overwriting it.

## New and missing channels

- **New channels** a source adds are put in Unsorted, or filed by your rules if **Auto-file new channels** is on in
  ⚙ Settings. Either way they're flagged **new**; find them with **Status ▾ → New** or **Needs review**.
- **Missing channels** (no longer on the DVR) stay where they were, marked *missing*, and keep being saved, the
  way Channels does it. Remove them with **Remove missing** when you're sure they're gone.
- If a whole source fails to load, its channels are kept as they were, not marked missing.

## Automatic updates

An update does what the app does when you open it and channels have changed, then saves:

- **New channels** are filed by your rules, inserted in channel-number order when the group is sorted that
  way, and flagged **new** for review. A new copy of a channel you already have from a higher-priority source
  goes to **Excluded**. Channels no rule can place go to **Unsorted**, which is saved at the end of the
  collection, so they still appear in the guide.
- **Event (dynamic) sources:** new events are added to their group in sort order; ended events are dropped.
- **Removed channels** are left in place, to be marked missing the next time you open the app. They're
  never dropped by an update.
- **Saving:** each collection the app manages is rewritten only if its contents would change.

It skips saving, and says why in **⚙ Settings → Automatic Updates**, when:

| Situation | What happens |
|---|---|
| A source didn't load (DVR busy, tuner offline) | The whole run is skipped and tried again next time |
| You have unsaved changes open in the app | New channels are filed, but nothing is written to the DVR until you click **Save to DVR** |
| A collection was edited in Channels since the app last saved it | That collection is left alone |
| A collection was deleted in Channels | It isn't recreated; the group is flagged in the app |
| You haven't opened the app or saved from it yet | Nothing happens until you have |

**When it runs:** every hour by default. Channels re-reads M3U playlists once a day unless a source is set
to refresh more often, and guide data once a day. An hourly check therefore picks up new channels soon after
the DVR does. A check that finds nothing writes nothing.
- **Change the schedule** in **⚙ Settings → Automatic Updates**: Off, 15 minutes up to once a day.
- **Set the default** with `LINEUP_UPDATE_EVERY`. What you choose in the app wins; pick **Default** there to go
  back to the environment value.
- **↻ Update Now** in the header runs one immediately.
- The header shows when the last update ran and when the next is due. Settings lists recent runs: what was
  added and where it went, what was saved, and what wasn't and why.

If the app is open in a browser when an update changes something, the page reloads itself to show it.

## Settings

**⚙ Settings** holds:

- **Channels DVR:** the DVR's address (IP or hostname, port 8089). An address entered here wins over the one the
  app was started with (`CHANNELS_DVR` or the command line) and takes effect at once. Switching to a different DVR
  asks first: your groups list the old DVR's channels.
- **Automatic Updates:** the schedule and recent runs.
- **Auto-file new channels**, **Playlist groups become groups**, how stacked duplicates are recognized, and
  whether Unsorted is saved.
- Display options, and **Export / Import layout** (your groups and choices, as a file).
- **About:** the version that's running. **About…** shows the release or branch, commit and build date, and the
  credits. **Copy diagnostics…** gives a summary to paste into a bug report: versions, kinds of sources and their
  channel counts, recent updates and problems. It contains no addresses, source names or channel names.

## Troubleshooting

- **"Can't reach DVR":** enter the right address on that screen, or in ⚙ Settings → Channels DVR. In Docker,
  use the DVR's LAN IP rather than `localhost`.
- **Reporting a problem:** ⚙ Settings → About → **Copy diagnostics…**, then
  [open an issue](https://github.com/orangator96/channels-lineup/issues/new/choose) and paste it.

- **"Couldn't load channels from …":** that source's channels keep their places, marked missing, and updates
  wait until it loads again. Try **Reload channels** in the connection panel.
- **An update says a collection "was changed in Channels":** open the app and **Save to DVR**. The
  confirmation shows what differs, and saving makes the app the owner again.
- **An update says you have unsaved changes:** open the app and save (or undo) your changes.
- **Couldn't read an M3U source's playlist:** **Sources… → Advanced → Read a playlist file…**.
- **Few channels categorized from guide data:** the DVR's guide export can be cut short on very large lineups;
  playlist groups and names still work.
- **Something looks wrong after saving:** fix it in the app and save again, or restore the collection from your
  backup with `curl -X PUT -H 'Content-Type: application/json' --data @collection.json http://<dvr>:8089/dvr/collections/channels/<slug>`.
