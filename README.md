# Channels Collection Sorter

A small local web app for arranging your Channels DVR channels into groups by type (Locals, News, Sports,
Movies, …), ordering the groups and the channels in them, and saving the result as one ordered channel
collection, such as **All Channels**.

It's one Python file. Nothing changes on your DVR until you click **New…** (creates an empty collection) or
**Save to DVR** (replaces one collection's channel list).

## Requirements

- **Python 3**, any recent version. No packages to install.
  Check with `python3 --version`. On a Mac without it, running `python3` offers to install Apple's
  command-line tools, which include it; or `brew install python`.
- A computer on the same home network as your Channels DVR.

## Run it

```bash
cd ~/projects/channels-collection-sorter
python3 channels_sorter.py 192.168.1.50        # your DVR's IP address
```

It checks it can reach the DVR, then opens **http://localhost:8090** in your browser.
Press **Ctrl+C** in Terminal to stop it.

**Finding your DVR's address:** it's the address you use for the Channels web admin, usually
`http://<ip>:8089`. Pass just the IP (port 8089 is assumed), or `ip:port` if yours is different.
If the DVR runs on this same computer, you can leave the address out.

### Options

| Option | Default | What it does |
|---|---|---|
| `--port 8091` | `8090` | Port for the sorter's page |
| `--host 0.0.0.0` | `127.0.0.1` | Allow other devices on your network to open the page (anyone on the network could then edit collections) |
| `--no-browser` | off | Don't open a browser automatically |

You can also set the DVR address with the `CHANNELS_DVR` environment variable.

## Run it on a server (Docker / Portainer)

Every push to `main` runs `.github/workflows/docker.yml`, which builds the image (amd64 + arm64) and
publishes it to `ghcr.io/orangator96/channels-lineup`.

1. Portainer → **Stacks → Add stack → Web editor**: paste `docker-compose.yml`, set `CHANNELS_DVR` to your DVR's address, **Deploy the stack**.
   If Portainer can't pull it, make the package public on GitHub (package → Package settings → Change visibility)
   or add ghcr.io under Portainer's **Registries** (your GitHub user + a token with `read:packages`).
2. Open `http://<server-ip>:8090`.
3. To keep the groups you made on your Mac: **Settings → Export layout** there, then **Import layout** on the server.

Your layout is kept in the `channels-sorter-data` volume (`/data` in the container), so it survives updates.
To update: push to GitHub, wait for the Action to finish, then in Portainer open the stack and
**Update the stack** with **Re-pull image** on.

Settings are environment variables: `CHANNELS_DVR`, `SORTER_PORT` (8090), `SORTER_DATA_DIR` (/data),
`SORTER_HOST` (0.0.0.0 in the image).

**Note:** on a server the page is reachable by anyone on your network, and it can change your DVR's
collections (never anything else). Don't forward its port to the internet.

## Developing

The UI lives in `src/ui.html` and the server in `src/server_template.py`; `python3 build.py` combines them
into `channels_sorter.py` (commit the result — CI checks it's current). `src/mock_dvr.py` is a fake DVR
on port 18089 for testing: `python3 src/mock_dvr.py & ./channels_sorter.py 127.0.0.1:18089`.

## Before the first run: back up

Optional, since the sorter can only change collections, but cheap:

1. **Whole DVR:** in the DVR web admin, **Settings → General → Library Database → Maintenance**, save a
   database backup. It's written to the `Database` folder inside your DVR's recordings folder.
2. **Just the collections:**
   ```bash
   curl -s http://192.168.1.50:8089/dvr/collections/channels > collections-backup-$(date +%F).json
   ```

## First run: use a test collection

1. Click **Auto-group unsorted**. Channels are filed by M3U playlist groups, guide data and channel names.
   Antenna channels are filed by **network affiliation**, not channel number: broadcast-network affiliates
   (ABC, CBS, NBC, FOX, PBS, CW…, from the DVR's Affiliate data or the channel name) go to **Local Stations**;
   networks like MeTV or Comet by what they are; a channel with no network that mostly airs sports, movies
   or kids' shows (over 55% of the day) goes there. Hover over a channel to see why it went where it did.
2. Fix anything misfiled by dragging it. Reorder groups by dragging their column headers.
3. Click **New…**, name it something like *All Channels Test*, then **Preview** and **Save to DVR**.
4. Look at the collection in the DVR web admin (Live TV → Collections) and apply it to one device.
5. When it looks right, save to your real collection.

## Using it

The screen, top to bottom: the **header** (collection to save into, **Collections…**, **Preview**, **Save to
DVR**). The connection indicator at the top left (`● your-dvr:8089 · 15 sources ▾`) opens a panel showing what
was loaded: guide data, playlist categories and any problems (an orange **!** appears when something needs
attention), with **Reload channels** and **Re-read guide**. Then the **toolbar** (filter, sources, review, then board tools: Jump to group, Arrange groups, Number
rows, ⚙ Settings, ••• more tools); and the **board** of groups. **Right-click any channel** for its actions.

- **Selecting and moving:** click a channel to select it; **⌘/Ctrl-click** or **Shift-click** to pick several.
  Drag to move them, or use the bar at the bottom to move selected channels to a group.
- **Groups:** **+ Group** adds one. Each column's **⋯** menu sorts it, renames, recolors, moves or deletes it.
  Renaming is safe: auto-filing remembers groups by identity, not name.
  **Re-file this group…** runs the current rules on just that group.
- **Suggestions, not surprises:** Auto-file Unsorted, Re-file this group, Re-file every channel and Resolve
  duplicates all show a list of proposed moves ("News → Sports · name matches ESPN") with a checkbox each, and
  move only what you leave ticked. A suggestion you untick is remembered and comes back **unticked** next
  time (marked "you declined this before"). Moving channels yourself is always just a move. New channels from a
  source are still filed automatically out of Unsorted (and flagged for review).
- **Adding and ordering groups:** **+ Group** asks for a name and a position. **Add group after this…** in a
  column's ⋯ menu inserts one right there. **Arrange groups** shows all groups as a compact list you can drag
  or move with ⇈ ↑ ↓ ⇊ buttons, much easier than dragging columns when you have many groups.
- **Where each group is saved** (column **⋯** menu): **in the main collection only** (default), **to a separate
  collection only**, or **both**. "Both" gives you, say, a News tab in the guide as well as News inside All
  Channels. A separate collection is named after the group, created on first save (or an existing collection
  with that name is reused, with a warning). **••• → Managed collections…** lists everything the sorter writes.
  - If you **delete** one of these collections in Channels, the sorter notices, stops writing it and flags the
    group (⋯ → *Recreate on next save* or *Stop saving it separately*). It never recreates one silently.
  - If a collection was **edited in Channels** since the sorter last saved it, the save confirmation says so
    before overwriting.
  - The sorter never deletes collections.
- **Sorting:** a column's **⋯** menu sorts that group by channel number, name (A–Z or Z–A), source, call sign,
  favorites first, HD first, your numbers, or reverses it. **••• → Sort every group by…** does all groups at once.
- **Ordering long lists without dragging:** click **# Number rows**. Each row gets a box with its position
  (10, 20, 30…). Type the numbers you want (decimals are fine: 15 goes between 10 and 20; **Enter** or the
  arrow keys move between boxes), then click **Sort by my numbers**. Rows without a valid number go to the end of
  their group. Your numbers are remembered. **Renumber rows 10, 20, 30…** in a column's menu resets them.
  Click **Done numbering** to drag again.
- **Top / Bottom** in the selection bar moves the selected channels to the top or bottom of their group.
- **Stacked copies:** Channels shows identical copies from different sources as one guide entry ("Stack
  Duplicates", by channel number or by guide data). The sorter matches that: such copies get a blue **×2** pill
  (and **stacked** on the extra copy), aren't duplicates to review, and move together. The setting is read from
  your DVR's global client settings when it's stored there; otherwise set it in **⚙ Settings** to match your apps.
- **Hidden channels:** channels you've hidden on the DVR are ignored completely: not shown, not saved, never
  duplicates or "missing". Unhide one in Channels and it shows up as a new channel.
- **Show: all sources ▾** (next to the filter box) is a view filter only: tick one or more sources to see just
  their channels; it doesn't change what's saved. **Sources…** (top bar, next to Collections…) decides what goes
  into your collections: it sets each source to **Include**, **Include as dynamic** or **Exclude**:
  - **Exclude:** its channels aren't saved, auto-filed or shown, but keep their places, so including it again
    restores them.
  - **Include as dynamic:** for channels that come and go, such as live events. They always go into one group
    (picked or created for the source), sorted automatically, with no NEW badges, and are dropped quietly when
    they end. A new dynamic group is saved to **a separate collection only** (for example "Events"), so All
    Channels stays your regular lineup and events get their own tab in the guide. Dynamic groups start collapsed in the
    sorter; click **Show** or use the column's **⋯ → Expand**.
  - With many sources, the source buttons become a dropdown and the dialog gets a filter box.
- **Why is a channel where it is?** Hover over it for a moment: a card next to the pointer says what placed it ("antenna (HDHomeRun) source",
  "M3U group …", "guide data: 92% …", "name matches …"), plus its M3U group, guide breakdown and duplicates.
- **Duplicates:** a channel is marked **dup** when another source has the same Gracenote station ID, the same
  XMLTV guide id (`tvg-id`), or the same name (ignoring "HD", "East/West" and punctuation), but never when the two have different
  Gracenote station IDs (two CBS affiliates are different channels). When auto-grouping,
  the sorter keeps the copy from your **highest-priority source** (the order your DVR lists its sources in,
  which is the priority order you set in its web admin) and moves the other copies to Excluded. **Click a dup badge** for a side-by-side comparison: why
  the sorter thinks they match (same Gracenote ID = very likely; same guide ID = probably; name only = check),
  and each copy's logo, number, Gracenote ID, affiliate, guide content, playlist group, description, source
  priority and current group. **Keep this one** or **Not a duplicate** on each copy. **••• → Resolve duplicates by source
  priority…** applies this to everything at once.
- **Unsorted** is your inbox: its **Auto-file N channels** button files them by the rules. It's saved at the
  end of the collection (turn that off in ⚙ Settings). **+ Add group** is the dashed column at the end.
  **Excluded** is never saved.
- **Collection dropdown** picks which collection to save into.
- **Filter box** (press `/`) and **source chips** narrow what's shown. They don't affect what's saved.
- **••• menu:** **Re-file every channel…** (auto-group everything again with the current rules),
  export or import your layout, use M3U group names as-is, import an M3U file, set a
  **borrowed category playlist** (for example a FastChannels feed, `http://<host>:5523/feeds/default/m3u/gracenote`),
  remove missing channels, reload channels from the DVR, re-read guide data, reset the layout.

### New and missing channels

- **Filters** (left of the toolbar; they only change what you see, never what's saved): name/number search,
  **Show: sources ▾** (tick one or more), and **Status ▾**: Needs review (new arrivals, undecided duplicates,
  missing), New, Undecided duplicates, All duplicates, Missing, Stacked. While a filter is on, a bar shows
  "Showing N of M channels" with matching actions (Resolve duplicates…, Mark these reviewed, Remove missing…)
  and **Clear filters**. On each row, pills show the state:
  orange **dup** = undecided (click to compare), green **dup** = decided, red **missing**, green **new**.
- **Source pill:** each row shows its source as a colored dot and a short name. Change the short names in
  **Sources…** (label field). With many sources, the source filter is a menu with the same colors.
  Select channels and click **Reviewed**, or decide a duplicate via its dup badge, to clear them.
  **••• → Mark everything as reviewed** clears all.
- **New channels** (since you last opened the sorter) get a green **NEW** badge. They're auto-filed if
  **Auto-group new channels** is on, otherwise they go to Unsorted. The **N new channels · review**
  chip shows just those. Moving a channel, or **••• → Mark all new channels as reviewed**, clears the badge.
- **Missing channels** (no longer on the DVR, or their source didn't load) stay in place, dimmed and
  labelled **missing**, and keep being saved, like Channels' own interface. Remove them with
  **••• → Remove missing channels…**. Removal takes effect on the DVR at your next save.

## Files

| File | What it is |
|---|---|
| `channels_sorter.py` | the app (server plus web page) |
| `channels_layout.json` | your groups, order and settings. Created on first run. Back it up if you care about it. |
| `DESIGN.md` | how it works, API notes, test checklist and roadmap |

## Troubleshooting

- **"Can't reach DVR":** check the IP. Open `http://<ip>:8089/devices` in a browser; it should show JSON.
- **A source shows "Couldn't load channels":** its channels are kept, marked missing. Try
  **••• → Reload channels from DVR**.
- **"Couldn't read" an M3U source:** use **Sources… → Advanced → Read a playlist file…** instead.
- **Few channels categorized from guide data:** see the guide notes in `DESIGN.md`. The DVR's XMLTV
  export may be capped on large lineups.
- **Port 8090 already in use:** run with `--port 8091`.
- **Something looks wrong after saving:** fix it in the sorter and save again, or put the collection back from
  your backup (needs `jq`: `brew install jq`):
  ```bash
  jq '.[] | select(.slug=="all-channels")' collections-backup-2026-12-02.json > restore.json
  curl -X PUT -H 'Content-Type: application/json' --data @restore.json \
    http://192.168.1.50:8089/dvr/collections/channels/all-channels
  ```
  Replace `all-channels` with the collection's slug (it's in the backup file) and use your backup's file name.
