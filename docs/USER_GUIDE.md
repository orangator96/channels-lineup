# Channels Lineup: User Guide

How to use Channels Lineup once it's running. Installation is in the [README](../README.md). The guide is also in
the app: click **?** in the toolbar, or a **?** next to a feature.

## Getting started

1. **Open the app.** The first time, it looks for your Channels DVR. Pick the one it found, or enter its address:
   the IP or hostname and port you use for the DVR's web admin (e.g. `192.168.1.50:8089`).
2. **Setup, step 1: Sources.** Choose how each source is used: **Include** (a normal source), **Include as
   dynamic** (channels that come and go, such as live sports events, get a group of their own that keeps itself
   current; sources that look like event feeds are already set to this, with the reason shown), or **Exclude**
   (left out of everything the app saves). See [Sources](#sources).
3. **Step 2: Save to.** Name a new collection, or pick one you already have. Saving replaces that collection's
   channels with your board, but its previous contents are kept (see [Earlier versions](#earlier-versions)).
4. **Step 3: Groups.** Untick any starting groups you don't want, rename them, or add your own.
5. **Step 4: Auto-file.** The app lists the moves its rules suggest ("CNN → News · name matches CNN"), each with a
   switch. Switch off any you disagree with, then click **Move**. (Every step has **Back**, and **Skip setup**
   leaves everything in Unsorted for you to arrange.)
6. **Arrange.** Drag channels between groups and drag columns to reorder them. **Add group** in the filter bar adds
   a group; a group's **✎** edits its name, where it's saved and its rules (see [Groups](#groups) and
   [Rules](#rules)).
7. **Save.** Click **Save to DVR**. Nothing is written to the DVR before this. The confirmation lists what will be
   written to each collection (**••• → Preview the saved order** shows the full list).
8. **Show the collection in Channels.** In the DVR's web admin, go to Settings → **Clients** → **Channel
   Collections** and add your collection. Collections only appear in the Channels apps
   once they're added there; see
   [Showing collections in Channels](#showing-collections-in-channels).
9. **Leave it running.** When the DVR's channels change, new channels are filed, saved and flagged for review.
   **Status → Needs review** shows them; **Status → Mark all reviewed…** clears them all at once.

You can change all of this later: **Sources**, the **Collection** menu in the header, and **Auto-file** at the top
of Unsorted.

Moving to a new install? ⚙ Settings → **Export layout** on the old one and **Import layout** on the new one brings
your groups, rules and choices across.

## The screen

| Area | What's there |
|---|---|
| Header | The **Collection** you save into, plus any others your groups also save to · **Sources** · DVR status (click it for what was loaded, any problems, **Reload channels** and **Refresh logos**) · **Update** (check the DVR now) · **Save to DVR** (a dot means unsaved changes) · **•••** whole-board tools · ⚙ Settings · **?** Help |
| Filter bar | Search (`/`) · one button per source, to show only those sources · the **Status** filter (Needs review, New, Duplicates, Missing, Stacked; pick several to combine them) · **Add group** · **Arrange groups** · **Jump to group** |
| Board | One column per group, in saved order. **Unsorted** (channels no rule matched yet) is a column like the others: drag it where you want it, and it's saved there (first makes new channels easy to spot). **Excluded** is last and is never saved. Each group's header has **✎** (edit), **⇅** (sort) and **⋯** (more) |
| ••• menu | Preview the saved order · Sort every group by · Re-file every channel · Auto-group unsorted using M3U group names · Remove empty groups |

Hover over a channel for its details: source, number, Gracenote ID, guide content, DVR categories, and the rule that
filed it (for a channel in Unsorted, the group the rules suggest, if any). Channels hidden on the DVR don't appear
and aren't saved.

## Moving and arranging channels

- Click a channel to select it; ⌘/Ctrl-click or Shift-click to select several. Drag them, or use the bar that
  appears next to them: **Move to** a group, **Auto-file** (file them by the rules), **Exclude**, move to the top or
  bottom of the group, **Reviewed**, and **Remove missing** when some are missing.
- Right-click a channel for its actions.
- **Set the order by typing numbers:** a group's **⇅ → Set the order by typing numbers…** puts a position box on each
  of its rows (10, 20, 30…). Type a position (**35** goes between 30 and 40), then **Apply order**; **Cancel** leaves
  the order as it was.

## Groups

A group is a column on the board and a section of the saved collection, in board order.

- **Add a group:** **Add group** (it opens the same editor as ✎: name, colour, where it's saved, rules), or a column's **⋯ → Add group after
  this…**.
- **Edit a group:** its **✎** opens **Edit group**: name, colour, where it's saved (below), its
  [rules](#rules), and **Delete group** (its channels go back to Unsorted).
- **Reorder:** drag a column header, or use **Arrange groups** for a compact list.
- **Sort a group:** its **⇅** (by number, name, source and more).
- **Column ⋯ menu:** Edit group…, Re-file this group…, Collapse, Select all, Remove missing channels, Add group
  after this…, Delete group.
- **Where a group is saved:** see below.

### Saving a group to its own collection

Each group is saved in one of three ways, chosen in **Edit group → Saved** (its ✎):

| Choice | Result |
|---|---|
| **Save in *main collection* only** (default) | The group is a section of the main collection, such as All Channels |
| **Save to a separate collection only** | The group becomes its own collection, such as "Sports", and is left out of the main one |
| **Save to both** | The group is in the main collection and also in its own collection |

A separate collection is named after the group. The next **Save to DVR** creates it, or uses an existing collection
with that name. Like any new collection, it then has to be added in Channels to show up in the apps (see
[Showing collections in Channels](#showing-collections-in-channels)).

Separate collections suit groups you want as their own tab or filter in the Channels apps: Sports, Kids, or an
event source. Switching a group back to the main collection only stops updating its separate collection; the
collection stays on the DVR until you remove it in Channels. **Collection → Managed collections…** lists every collection the app
writes.

## Rules

Rules decide which group a channel goes to. Every group has its own rules; they're in the group's **✎ → Edit
group**, under the name.

### How a channel is filed

The rules of all groups are checked together and the first match decides:

1. Your own **rules with conditions**, in board order.
2. For **antenna** channels, in this order: the station's network, from the DVR's station list (KCVT → CBS, its
   7.2 → MeTV); name words, then a network name in the channel's name; then a station's main channel (7.1) or a
   channel named by its call sign (KCVT-HD) goes to the local group, the one marked **Antenna channels that nothing
   else matches go here** (Local Stations); then guide data, if one category fills at least 55% of the next 3
   days; anything left goes to the local group. A local station from another source, such as YouTube TV's local
   CBS, also goes to the local group.
3. **Known networks:** a channel whose whole name is a well-known network (TNT, ESPN, TCM, HGTV…) goes to that
   network's group, whatever its listings hold this week.
4. For channels from **playlists**: the playlist group or genre. A playlist group no rule recognizes becomes a group
   with that name (switch this off in ⚙ Settings → **New groups from playlist categories**). Labels that aren't
   categories are skipped: quality tags such as HD or 4K, catch-alls such as "General", and a label every
   channel of a source has.
5. **Guide data,** when one kind of program fills at least half of the next 3 days.
6. **DVR categories:** categories the DVR itself lists for the channel.
7. **Channel name or call sign.**
8. **Guide data** again, for a mixed schedule: the kind of program that fills the most time.

Within each step, rules you added are checked before the default rules. A channel no rule matches stays in Unsorted.

### The Rules dialog

The dialog lists the group's rules. Each rule is either a word list or a rule with conditions.

- **Add a word:** type it in the rule's box and press Enter (several at once: separate them with commas). Click ×
  on a word to remove it.
- **Add a rule:** **+ Rule with conditions**, or **+ Word list…** and pick the kind.
- **Delete a rule:** the bin icon.
- **Restore defaults** puts back the rules the group started with; rules you added stay.
- The bottom line shows, as you edit, how many channels the rules match and how many would move.
- **Save rules** keeps the changes and lists the channels that would move, each with a switch. Switch off any that
  should stay where they are, then click **Move**. Cancel there keeps the rules without moving anything.

### Word lists

| Kind | Matches |
|---|---|
| Known network | The channel's whole name, ignoring HD, East/West and punctuation (e.g. `tnt`, `a&e`) |
| Channel name or call sign | Words in the channel's name or call sign |
| Playlist group or genre | The M3U `group-title` or `tvc-guide-genres` of playlist channels |
| Guide category | Gracenote categories of the programs the channel airs over the next 3 days |
| DVR channel category | Categories the DVR lists for the channel |
| Broadcast network (antenna) | A local station's network (from the DVR's station list), or a network name in its name |
| Guide language | The language of most of the channel's guide, e.g. `es` |

Each list matches its words one of four ways: **whole word** (`cnn` matches "CNN International", not "CNNi"),
**word starting with** (`document` matches "Documentary"), **contains** (anywhere in the text) or
**is exactly**. Upper and lower case don't matter. A word written `/like this/` is a regular expression (shown in
a code font).

Two switches appear on some lists: **Also use for antenna channels** (name lists) and **Wins outright when it fills at
least half the listings** (guide lists: the group wins whenever this category fills half of the next 3 days, before
any other category is considered).

### Rules with conditions

A rule with conditions matches when **all** of its conditions match (or **any**, if you choose). Conditions:

| Condition | Example |
|---|---|
| Name or call sign | contains `4K` |
| Source is | YouTube TV |
| Playlist group | contains `Sports` |
| Guide airs at least N% of a category | 50% of `Sports` |
| DVR category | contains `Movie` |
| Gracenote ID is | `10035, 10036` |
| Channel number between | 2 and 69.9 |
| Antenna channel | yes / no |
| Affiliate | contains `NBC` |
| HD | yes / no |

Switch on **not** to match the channels a condition does *not* describe. For example, all ESPN channels except
ESPN Deportes:

| | Condition | | |
|---|---|---|---|
| | Name or call sign | starts with | `ESPN` |
| **not** | Name or call sign | has the word | `Deportes` |

These rules are checked before everything else, so they're the way to override the defaults for particular channels.

#### Matching text

Name, playlist group, DVR category and affiliate conditions can match their text several ways. Upper and lower case
never matter, and extra spaces are ignored. A name condition checks the channel's name and its call sign separately,
and matches if either does.

| Way | Matches | Example | Matches | Doesn't match |
|---|---|---|---|---|
| **contains** | the text anywhere | `sports` | Fox Sports 1, NBC Sports Bay Area | |
| **has the word** | a whole word | `FX` | FX, FX HD | FXX, FXM |
| **starts with** | the beginning | `ESPN` | ESPN, ESPN2, ESPN News | Watch ESPN |
| **is exactly** | the whole text, nothing more | `CNN` | CNN | CNN International |
| **matches** | a simple pattern (below) | `ESPN*` | ESPN2, ESPN News | Watch ESPN |
| **matches regex** | a regular expression (below) | `^ESPN\d?$` | ESPN, ESPN2 | ESPN News |

**Simple patterns** (*matches*) work like file names on a computer, against the whole text:

- `*` stands for any number of characters, including none: `ESPN*` matches ESPN, ESPN2 and ESPN News;
  `*Sports*` matches anything with "sports" in it.
- `?` stands for exactly one character: `FOX ?` matches FOX 5 and FOX 9, but not FOX 11.
- Everything else means itself, including `.`, `(` and `+`.

**Regular expressions** (*matches regex*) are for people who already know them; everything above covers most needs
without one. They're JavaScript regular expressions, case-insensitive, found anywhere in the text unless you anchor
them with `^` (start) and `$` (end). A few that come up:

| Regex | Matches |
|---|---|
| `^ESPN\d?$` | ESPN, and ESPN followed by one digit (ESPN2) |
| `^(CNN\|HLN)$` | exactly CNN or HLN |
| `\b4K\b` | the word 4K anywhere |
| `^(?!.*Deportes)` | anything without "Deportes" (the *not* switch does this more simply) |

A regex that can't be read matches nothing, and the editor says so under it.

The lists in the default rules match their words a little differently; see *The Rules dialog* above.

### Default rules

Every group starts with default rules for its category: News, Sports, Movies, Kids & Family, and so on. They're
ordinary rules: edit them like any other. An edited default is labelled *default, edited*. A default you haven't
edited is updated when a later version improves it. Deleting a group deletes its rules.

### Examples

**A channel keeps going to the wrong group.** Open the right group's ✎, add the channel's name to
**Channel name or call sign**, and save. If another group's rule wins, add a rule with conditions instead
(*Name or call sign contains* the name); those are checked first.

**A group for 4K channels.** Add a group named "4K". In its ✎, click **+ Rule with conditions** and set
*Name or call sign contains* `4K`. Save, and turn on the moves.

**Everything from one source in one group.** + Rule with conditions: *Source is* that source.

**A group per playlist group.** Add a group named "Anime". In its ✎, **+ Word list… → Playlist group or genre**,
add `anime`. Playlist channels in an "Anime" group-title go there.

**Split sports events from sports networks.** Make a "Sports Events" group with a rule *Guide airs at least*
70% of `Sports event`. Channels that mostly air live events go there; ESPN and the like stay in Sports.

## Filing and re-filing

- **Auto-file** (top of the Unsorted column) files everything in Unsorted by the rules.
- **Re-file this group…** (column ⋯) and **••• → Re-file every channel…** check channels already filed.
- **Auto-file** in the selection bar files just the selected channels, straight away.

The first three show the proposed moves with a switch, and nothing moves until you click **Move**. A move you switch off is
remembered and comes back switched off next time.

## Duplicates and stacks

The same channel can come from several sources (antenna, TV Everywhere, a playlist). The app matches copies by
Gracenote station ID, then guide ID, then name. Two channels that match only by name aren't duplicates if their guides show different programs, and
channels with different Gracenote IDs are never duplicates. (Some playlist sources put their own IDs where the
Gracenote ID would be; those aren't compared.) The copy from
the highest-priority source (the order on the DVR's sources page) is kept and the others go to **Excluded**.

- A **dup** pill marks a duplicated channel: orange is undecided, green is decided. Click it to compare the copies
  side by side (logo, number, Gracenote ID, guide content, source priority, and why they match), then choose
  **Keep this one** or **Not a duplicate**.
- **Status → Duplicates**, then **Resolve duplicates…** in the bar that appears, decides all of them at once.
- **Stacks:** when Channels' "Stack Duplicates" setting merges copies into one guide entry, the app treats them as
  one channel, marked with a blue **×2**, and moves them together.

## Sources

**Sources** lists every source on the DVR. For each one, choose how it's used and give it a short label (shown on
every channel from it).

| Setting | Use it for | What happens |
|---|---|---|
| **Include** | Regular sources: antenna, TV Everywhere, FAST playlists | Channels are filed by the rules into your groups. A channel that disappears stays in place, marked missing |
| **Include as dynamic** | Event sources, whose channels come and go: live games, pay-per-view, PrismCast or FastChannels event feeds | All the source's channels go into one group, kept sorted. New events are added automatically; ended events are removed, not marked missing |
| **Exclude** | Sources you don't want in any collection | Channels are left out of everything the app saves |

For a dynamic source, choose its group (an existing one, or **New group…**) and the order its channels are sorted
in, such as by channel number or by name. Rules and duplicate checks don't apply to its channels. A dynamic
source's group is often saved as its own collection, giving an "Events" tab in the Channels apps (see
[Saving a group to its own collection](#saving-a-group-to-its-own-collection)).

When you change a source that already has channels on your board, **Apply** first lists what will happen, one
line per source: for example, *Events: 12 channels move from Sports (10), Unsorted (2) into the "Events" group; 3
missing channels (ended) are forgotten*. Choose **Apply** to go ahead or **Cancel** to leave everything as it was.

If an event source was first filed like a regular source, its ended events show as missing until you switch it to
**Include as dynamic**; switching forgets them.

The source buttons in the filter bar only change what's on screen, not what's saved.

## Saving to the DVR

Choose the collection in the header (or create one with its **New collection…**), then click **Save to DVR**. The
confirmation lists every collection that will be written, each with a switch: switch one off to leave it
unchanged this time. Its changes stay unsaved until a later save.

- The app replaces only a collection's channel list. It never renames or deletes a collection.
- Groups saved separately are written to their own collections. **Collection → Managed collections…** lists every collection the app
  writes and its state; **Rename…** there renames one on the DVR.
- If a collection was changed in Channels since the app last saved it, the confirmation says so before
  overwriting it.
- If a collection the app writes is deleted in Channels, the app stops writing it and flags the group. The group's
  ⋯ menu can recreate it or stop saving it separately.
- **Unsorted** is saved like any other group, at its place on the board. **Excluded** never is: to keep a
  channel out of your collections, move it to Excluded.

### Showing collections in Channels

The app writes collections on the DVR, but Channels shows a collection in its apps only after it's added in the DVR's
settings. In the DVR's web admin, go to Settings → **Clients** → **Channel Collections** and add the
collection. Do this once for each collection the app creates: the main one, and
each group saved separately. The order you add them in is the order they appear in the apps. Set it there for every
device, or per device for one TV. After a save that creates a collection, the app
reminds you.

### Earlier versions

Before each save over a collection, the app keeps what it held: the last 10 versions per collection. To go back,
open **Collection → Managed collections…**, click **Versions…** next to the collection and choose **Restore**. The current contents
are kept as a version too, so a restore can be undone.

A restored collection counts as changed in Channels: automatic updates leave it alone, and the next **Save to DVR**
asks before overwriting it.

## New and missing channels

- **New channels** are filed by the rules (or go to Unsorted if **Auto-file new channels** is off in ⚙ Settings).
  They're flagged **new**; **Status → New** or **Needs review** shows them.
- **Missing channels** (no longer on the DVR) stay where they are, marked *missing*, and are still saved. They
  count as needing review. **Status → Remove all missing channels…** removes them from every group; the
  selection bar's **Remove missing** removes just the selected ones.
- **Clearing reviews:** with a Status filter on, **Mark these reviewed** clears just the channels shown;
  **Status → Mark all reviewed…** clears every one.
- Entries in the collection you save to that aren't on the DVR (e.g. ended events) also show as missing; choosing
  another collection drops them.
- If a whole source fails to load, its channels keep their places and aren't marked missing.

## Automatic updates

The app updates when your DVR says its channels changed (about a minute and a half later, so a burst of changes
becomes one update), when you click **Update** in the header, shortly after the app starts, and on a schedule as a
safety net (once a day by default; Settings → Automatic updates). Each update:

- files new channels by the rules and flags them for review (a new lower-priority copy of a channel you already
  have goes to Excluded; channels no rule matches go to Unsorted);
- adds new events to event-source groups and removes ended ones;
- marks removed channels missing, leaving them in place (and clears the mark when they come back);
- saves each collection whose contents changed, unless **Save to the DVR after an update** is off in Settings (then
  updates change the board only, and you save when you're ready).

An update doesn't save when:

| Situation | What happens |
|---|---|
| A source didn't load | The update is skipped and tried again next time |
| You have unsaved changes in the app | New channels are filed; nothing is written to the DVR until you click **Save to DVR** |
| A collection was changed in Channels since the app last saved it | That collection is left alone |
| A collection was deleted in Channels | It isn't recreated; the group is flagged |
| The app hasn't been opened, or hasn't saved yet | Nothing happens until it has |

**⚙ Settings → Automatic updates** sets the schedule (off, or every 15 minutes up to once a day) and lists recent
updates: what was added and where, what was saved, and anything not saved, with the reason. The header shows the
last and next update. A page left open picks up an update's changes and shows a notice.

## Logos

Logos come from your sources (the DVR, or the address in an M3U playlist). A channel without one gets its station's
logo from the guide when there is one. The app keeps a copy of each logo and checks once a day whether it changed. If a logo changed or didn't load, click the DVR status at the top, then
**Refresh logos**: every logo is fetched again as it's shown.

## Settings

- **Channels DVR:** the DVR's address (IP or hostname, port 8089). Takes effect immediately. Switching to a
  different DVR asks first.
- **Automatic updates:** schedule and recent updates.
- **Filing and saving:** **Auto-file new channels**; **Save to the DVR after an update** (off means updates only
  change the board, and you save when you're ready); **New groups from playlist categories**; and how Channels
  stacks duplicates.
- **Compact columns**, and **Export / Import layout** (your groups, rules and choices as a file).
- **Danger zone:** **Reset layout…** puts the default groups back and every channel in Unsorted. **Start over…**
  forgets everything the app has stored (layout, rules, the DVR address, the schedule and its history, logos), so
  the next visit starts with setup; you can keep the collection backups. Nothing on the DVR changes.
- **About:** the running version. **About…** shows the release or branch, commit and build date.
  **Copy diagnostics…** gives a summary for bug reports, without addresses, source names or channel names.

## Troubleshooting

- **"Can't reach DVR" / "No Channels DVR answered":** the message says what the address resolves to from the
  app's server and what happened with each address. Enter a different address on that screen or in ⚙ Settings →
  Channels DVR. In a container, use the DVR's LAN IP rather than `localhost`. If the DVR runs on the same server, try
  `host.containers.internal:8089` (Podman) or `host.docker.internal:8089` (Docker Desktop). A message about IPv6 means the name resolves to an IPv6 address the container can't
  use: enter the DVR's IPv4 address instead.
- **"The Channels DVR … isn't set up yet":** open the DVR in a browser and sign in to your Channels account.
- **"Couldn't load channels from …":** that source's channels keep their places and updates wait until it loads.
  Try **Reload channels** in the connection panel.
- **An update says a collection "was changed in Channels":** open the app and **Save to DVR**; the confirmation
  shows the difference.
- **An update says you have unsaved changes:** save or undo them in the app.
- **A playlist source's groups weren't read:** **Sources → Advanced → Read a playlist file…**.
- **Slow to open:** the board appears once the DVR's channel lists arrive; playlist categories and guide data fill in
  after. The DVR status panel's **Load times** line shows how long each part took, and **Copy diagnostics…**
  includes it.
- **Few channels categorized by guide data:** the DVR's guide export can be cut short on very large lineups;
  playlist groups and names still work.
- **Undo a save:** **Collection → Managed collections… → Versions… → Restore** (see [Earlier versions](#earlier-versions)).
- **Report a problem:** ⚙ Settings → About → **Copy diagnostics…**, then
  [open an issue](https://github.com/orangator96/channels-lineup/issues/new/choose) and paste it.
