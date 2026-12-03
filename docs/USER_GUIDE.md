# Channels Lineup: User Guide

How to use Channels Lineup once it's running. Installation is in the [README](../README.md). The guide is also in
the app: click **?** in the toolbar, or a **?** next to a feature.

## Getting started

1. **Open the app** and enter your Channels DVR's address: its IP or hostname with port 8089 (e.g.
   `192.168.1.50:8089`), the same address you use for the DVR's web admin. Every channel from every source starts
   in **Unsorted**.
2. **Set up your sources first: click Sources…** For each source, choose:
   - **Include**: a normal source.
   - **Include as dynamic**: a source whose channels come and go, such as live sports events. Its channels always
     go to their own group, sorted automatically, and ended ones disappear on their own. See [Sources](#sources).
   - **Exclude**: left out of your collections.

   Do this before filing, so event channels don't end up spread across your groups.
3. **Choose the collection** to save into, in the header: **New…** creates one, or pick an existing one. Saving
   replaces an existing collection's channels with your board (its previous contents are kept, see
   [Earlier versions](#earlier-versions)). Entries in it that aren't on the DVR any more show as missing.
4. **Click Auto-file** at the top of the Unsorted column. A list of moves appears ("CNN → News · name matches
   CNN"), each with a switch. Switch off any you disagree with, then click **Move**.
5. **Arrange.** Drag channels between groups and drag columns to reorder groups. Use **+ Group** to add a group and
   **Rules…** to change what gets filed where (see [Groups](#groups) and [Rules](#rules)).
6. **Save.** Check the result with **Preview**, then click **Save to DVR**. The collection's previous contents are
   kept, so you can go back (see [Earlier versions](#earlier-versions)).
7. **Show the collection in Channels.** In the DVR's web admin, go to Settings → **Channel Collections** →
   **Add Collection** and add it. A collection only appears in the Channels apps once it's added there; see
   [Showing collections in Channels](#showing-collections-in-channels).
8. **Leave it running.** New channels are filed and saved automatically and flagged for review
   (**Status ▾ → Needs Review**).

Moving to a new install? ⚙ Settings → **Export layout** on the old one and **Import layout** on the new one brings
your groups, rules and choices across.

## The screen

| Area | What's there |
|---|---|
| Header | Connection status (click it for what was loaded and any problems) · **↻ Update Now** · the collection to save into · **New…** · **Sources…** · **Collections…** · **Preview** · **Save to DVR** |
| Toolbar | Filters: search (`/`), **Show** (sources), **Status** (Needs Review, New, Duplicates, Missing, Stacked; turn on several to combine them). Tools: Jump to Group, **+ Group**, **Rules…**, Arrange Groups, **# Number Rows**, ••• more (including **About**), ⚙ Settings, **?** Help |
| Board | One column per group, in saved order. **Unsorted** is first; **Excluded** is last and is never saved |

Hover over a channel for its details: source, number, Gracenote ID, guide content, and the rule that filed it.
Channels hidden on the DVR don't appear and aren't saved.

## Moving and arranging channels

- Click a channel to select it; ⌘/Ctrl-click or Shift-click to select several. Drag them, or use the bar at the
  bottom of the screen.
- Right-click a channel for its actions.
- **# Number Rows** shows a position box on every channel. Type positions (10, 20, 30; decimals go in between),
  then click **Sort by My Numbers**.

## Groups

A group is a column on the board and a section of the saved collection, in board order.

- **Add a group:** **+ Group** in the toolbar, the **+ Add Group** column at the end of the board, or a column's
  **⋯ → Add group after this…**.
- **Reorder:** drag a column header, use **⋯ → Move left / Move right**, or **Arrange Groups** for a compact list.
- **Column ⋯ menu:** Rules…, Re-file this group…, sort (by number, name, source and more), Rename…, Change
  colour, Collapse, where the group is saved, and Delete group (its channels go back to Unsorted).
- **Where a group is saved:** see below.

### Saving a group to its own collection

Each group is saved in one of three ways, chosen in its column's **⋯** menu:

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
collection stays on the DVR until you remove it in Channels. **Collections…** lists every collection the app
writes.

## Rules

Rules decide which group a channel goes to. Every group has its own rules; open them with **Rules…** in the
toolbar (then pick the group) or the column's **⋯ → Rules…**.

### How a channel is filed

The rules of all groups are checked together and the first match decides:

1. Your own **rules with conditions**, in board order.
2. For **antenna** channels: the network affiliation the DVR reports, then name words, then a network name in the
   channel's name, then guide data (a category filling at least 55% of the next 24 hours). Anything left goes to
   the group marked **Antenna channels that nothing else matches go here**.
3. For channels from **playlists**: the playlist group or genre. A playlist group no rule recognizes becomes a group
   with that name (switch this off in ⚙ Settings → **Playlist groups become groups**). Labels that aren't
   categories are skipped: quality tags such as HD or 4K, catch-alls such as "General", and a label every
   channel of a source has.
4. **Guide data:** the kind of program that fills most of the next 24 hours.
5. **DVR categories:** categories the DVR itself lists for the channel.
6. **Channel name or call sign.**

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
| Channel name or call sign | Words in the channel's name or call sign |
| Playlist group or genre | The M3U `group-title` or `tvc-guide-genres` of playlist channels |
| Guide category | Gracenote categories of the programs the channel airs over the next 24 hours |
| DVR channel category | Categories the DVR lists for the channel |
| Broadcast network (antenna) | An antenna channel's network affiliation, or a network name in its name |
| Guide language | The language of most of the channel's guide, e.g. `es` |

Each list matches its words one of four ways: **whole word** (`cnn` matches "CNN International", not "CNNi"),
**word starting with** (`document` matches "Documentary"), **contains** (anywhere in the text) or
**is exactly**. Upper and lower case don't matter. A word written `/like this/` is a regular expression (shown in
a code font).

Two switches appear on some lists: **Also use for antenna channels** (name lists) and **Wins outright when it's at
least half the day** (guide lists: the group wins whenever this category fills half of the next 24 hours, before
any other category is considered).

### Rules with conditions

A rule with conditions matches when **all** of its conditions match (or **any**, if you choose). Conditions:

| Condition | Example |
|---|---|
| Name or call sign contains | `4K` |
| Source is | YouTube TV |
| Playlist group contains | `Sports` |
| Guide airs at least N% of a category | 50% of `Sports` |
| DVR category contains | `Movie` |
| Gracenote ID is | `10035, 10036` |
| Channel number between | 2 and 69.9 |
| Antenna channel | yes / no |
| Affiliate contains | `NBC` |
| HD | yes / no |

These rules are checked before everything else, so they're the way to override the defaults for particular channels.

### Default rules

Every group starts with default rules for its category: News, Sports, Movies, Kids & Family, and so on. They're
ordinary rules: edit them like any other. An edited default is labelled *default, edited*. A default you haven't
edited is updated when a later version improves it. Deleting a group deletes its rules.

### Examples

**A channel keeps going to the wrong group.** Open the right group's Rules…, add the channel's name to
**Channel name or call sign**, and save. If another group's rule wins, add a rule with conditions instead
(*Name or call sign contains* the name); those are checked first.

**A group for 4K channels.** + Add Group, name it "4K". In its Rules…, click **+ Rule with conditions** and set
*Name or call sign contains* `4K`. Save, and turn on the moves.

**Everything from one source in one group.** + Rule with conditions: *Source is* that source.

**A group per playlist group.** + Add Group "Anime". In its Rules…, **+ Word list… → Playlist group or genre**,
add `anime`. Playlist channels in an "Anime" group-title go there.

**Split sports events from sports networks.** Make a "Sports Events" group with a rule *Guide airs at least*
70% of `Sports event`. Channels that mostly air live events go there; ESPN and the like stay in Sports.

## Filing and re-filing

- **Auto-file** (top of the Unsorted column) files everything in Unsorted by the rules.
- **Re-file this group…** (column ⋯) and **••• → Re-file every channel…** check channels already filed.
- **File these for me** (bottom bar, with channels selected) files just those channels.

Each shows the proposed moves with a switch, and nothing moves until you click **Move**. A move you switch off is
remembered and comes back switched off next time.

## Duplicates and stacks

The same channel can come from several sources (antenna, TV Everywhere, a playlist). The app matches copies by
Gracenote station ID, guide ID and name; channels with different station IDs are never duplicates. The copy from
the highest-priority source (the order on the DVR's sources page) is kept and the others go to **Excluded**.

- A **dup** pill marks a duplicated channel: orange is undecided, green is decided. Click it to compare the copies
  side by side (logo, number, Gracenote ID, guide content, source priority, and why they match), then choose
  **Keep this one** or **Not a duplicate**.
- **••• → Resolve duplicates by source priority…** decides all of them at once.
- **Stacks:** when Channels' "Stack Duplicates" setting merges copies into one guide entry, the app treats them as
  one channel, marked with a blue **×2**, and moves them together.

## Sources

**Sources…** lists every source on the DVR. For each one, choose how it's used and give it a short label (shown on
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

**Show ▾** in the toolbar only filters what's on screen; it doesn't change what's saved.

## Saving to the DVR

Choose the collection in the header (or create one with **New…**), check it with **Preview**, then click
**Save to DVR**. The confirmation lists every collection that will be written.

- The app replaces only a collection's channel list. It never renames or deletes a collection.
- Groups saved separately are written to their own collections. **Collections…** lists every collection the app
  writes and its state.
- If a collection was changed in Channels since the app last saved it, the confirmation says so before
  overwriting it.
- If a collection the app writes is deleted in Channels, the app stops writing it and flags the group. The group's
  ⋯ menu can recreate it or stop saving it separately.
- **Unsorted** is saved at the end of the main collection (switch this off in ⚙ Settings). **Excluded** never is.

### Showing collections in Channels

The app writes collections on the DVR, but Channels shows a collection in its apps only after it's added in the DVR's
settings. In the DVR's web admin, go to Settings → **Channel Collections**, click **Add Collection** and pick the
collection. Do this once for each collection the app creates: the main one, and each group saved separately. The
order there is the order the collections appear in the apps. After a save that creates a collection, the app
reminds you.

### Earlier versions

Before each save over a collection, the app keeps what it held: the last 10 versions per collection. To go back,
open **Collections…**, click **Versions…** next to the collection and choose **Restore**. The current contents
are kept as a version too, so a restore can be undone.

A restored collection counts as changed in Channels: automatic updates leave it alone, and the next **Save to DVR**
asks before overwriting it.

## New and missing channels

- **New channels** go to Unsorted, or are filed by the rules when **Auto-file new channels** is on (⚙ Settings).
  They're flagged **new**; find them with **Status ▾ → New** or **Needs review**.
- **Missing channels** (no longer on the DVR) stay where they are, marked *missing*, and are still saved. Remove
  them with **Remove missing** in a column's ⋯ menu or **•••**.
- If a whole source fails to load, its channels keep their places and aren't marked missing.

## Automatic updates

The app checks the DVR on a schedule (every hour by default) and when you click **↻ Update Now**. Each update:

- files new channels by the rules and flags them for review (a new lower-priority copy of a channel you already
  have goes to Excluded; channels no rule matches go to Unsorted);
- adds new events to event-source groups and removes ended ones;
- marks removed channels missing, leaving them in place;
- saves each collection whose contents changed.

An update doesn't save when:

| Situation | What happens |
|---|---|
| A source didn't load | The update is skipped and tried again next time |
| You have unsaved changes in the app | New channels are filed; nothing is written to the DVR until you click **Save to DVR** |
| A collection was changed in Channels since the app last saved it | That collection is left alone |
| A collection was deleted in Channels | It isn't recreated; the group is flagged |
| The app hasn't been opened, or hasn't saved yet | Nothing happens until it has |

**⚙ Settings → Automatic Updates** sets the schedule (off, or every 15 minutes up to once a day) and lists recent
updates: what was added and where, what was saved, and anything not saved, with the reason. The header shows the
last and next update. A page left open reloads itself when an update changes something.

## Settings

- **Channels DVR:** the DVR's address (IP or hostname, port 8089). Takes effect immediately. Switching to a
  different DVR asks first.
- **Automatic Updates:** schedule and recent updates.
- **Auto-file new channels**, **Playlist groups become groups**, how stacked duplicates are recognized, and whether
  Unsorted is saved.
- **Compact columns**, and **Export / Import layout** (your groups, rules and choices as a file).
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
- **A playlist source's groups weren't read:** **Sources… → Advanced → Read a playlist file…**.
- **Few channels categorized by guide data:** the DVR's guide export can be cut short on very large lineups;
  playlist groups and names still work.
- **Undo a save:** **Collections… → Versions… → Restore** (see [Earlier versions](#earlier-versions)).
- **Report a problem:** ⚙ Settings → About → **Copy diagnostics…**, then
  [open an issue](https://github.com/orangator96/channels-lineup/issues/new/choose) and paste it.
