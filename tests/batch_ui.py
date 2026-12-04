# Live-testing fixes: stale-channel banner, combined Status filters, toolbar + Group / Rules…, About in •••,
# Channels' merge_mode setting, labels like "HD" never becoming groups
import json, os, sys, importlib.util
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
missing = lambda pg: pg.evaluate("[...S.channels.values()].filter(c => c.missing).length")
import subprocess
js = subprocess.run(["node", "-e", """
const E = require('./src/engine.js');
const generic = ['HD','hd','4K','UHD','General','Uncategorized'].every(x => E.GENERIC_PLAYLIST.test(x)) && !E.GENERIC_PLAYLIST.test('Sports');
const mk = (u, d, g, n) => ({ uid: u, deviceId: d, m3uGroup: g, name: n, number: '1', hdhr: false, missing: false, key: u, altKeys: [], categories: [], m3uGenres: '', raw: {}, callsign: '', hd: true, favorite: false });
const sn = new E.Snapshot({}); sn.devices = [{ DeviceID: 'M3U-A' }, { DeviceID: 'M3U-B' }];
for (let i = 0; i < 6; i++) sn.ch.set('M3U-A|' + i, mk('M3U-A|' + i, 'M3U-A', 'Feed', 'Show ' + i));
for (let i = 0; i < 6; i++) sn.ch.set('M3U-B|' + i, mk('M3U-B|' + i, 'M3U-B', ['Zorbing', 'Quilting'][i % 2], 'Other ' + i));
const lu = new E.Lineup(sn, null), vague = [...lu.rules.vague].map(x => x.split(String.fromCharCode(0)));
// guide station logos: a channel with no logo of its own takes its station's; only antenna lineups mark a station local
const st = E.stationTable({ 'USA-OTA1': { '19600': { callSign: 'WFNKDT', affiliateCallSign: 'CBS', preferredImage: { uri: 'https://x/cbs.png' } } },
  'X-TVE': { '59684': { callSign: 'DISNHD', preferredImage: { uri: 'https://x/disney.png' } } } });
const sn2 = new E.Snapshot({ stations: async () => st }); sn2.io = { stations: async () => st }; sn2.progress = () => {};
const dis = mk('T|1', 'T', '', 'Disney Channel'); dis.raw = { Station: '59684' }; dis.logo = '';
const cbs = mk('T|2', 'T', '', 'WFNK'); cbs.raw = { Station: '19600' }; cbs.logo = 'https://own.png';
sn2.ch.set(dis.uid, dis); sn2.ch.set(cbs.uid, cbs);
sn2.loadStations().then(() => console.log(JSON.stringify({ logos: [dis.logo, cbs.logo], ota: [!!dis.ota, !!cbs.ota], aff: cbs.affiliate })));
console.log(JSON.stringify({ generic, vagueA: vague.some(([d, g]) => d === 'M3U-A' && g === 'Feed'), vagueB: vague.some(([d]) => d === 'M3U-B'), guessA: lu.guess(sn.ch.get('M3U-A|0')), guessB: lu.guess(sn.ch.get('M3U-B|0')) }));
"""], capture_output=True, text=True, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
lines = (js.stdout or "").strip().splitlines(); r = json.loads(lines[0]) if js.returncode == 0 and lines else {}
r2 = json.loads(lines[1]) if len(lines) > 1 else {}
if js.returncode: print(js.stderr)
ok(r.get("generic"), "quality tags and catch-alls are generic")
ok(r2.get("logos") == ["https://x/disney.png", "https://own.png"], f"a channel with no logo gets its guide station's; its own logo wins ({r2.get('logos')})")
ok(r2.get("ota") == [False, True] and r2.get("aff") == "CBS", "only antenna lineups make a station local")
ok(r.get("vagueA") and not r.get("vagueB"), "a label every channel of a source has is not a category")
ok(r.get("guessA") is None and r.get("guessB") == [{"name": "Zorbing"}, "M3U group “Zorbing”"], "…so it doesn't become a group, while a real one does")
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch", timeout=20000); pg.wait_for_timeout(500)
    ok(pg.input_value("#collSel") == "", "first run: no collection is chosen for you")
    ok(not pg.is_visible("#banner") and missing(pg) == 0, "…so nothing is missing and there's no banner")
    pg.click("#saveBtn"); pg.wait_for_selector("#modalBg.show"); ok("Where should this be saved" in pg.inner_text("#modal"), "Save asks where to save"); pg.click("#modal [data-cancel]")
    pg.select_option("#collSel", "all"); pg.wait_for_timeout(700)
    ok(missing(pg) == 1, "choosing “All” shows its entry that isn't on the DVR as missing")
    pg.select_option("#collSel", "news"); pg.wait_for_timeout(700)
    ok(missing(pg) == 0, "…and choosing another collection drops it again")
    pg.select_option("#collSel", "all"); pg.wait_for_timeout(700)
    order = pg.evaluate("[...document.querySelectorAll('header button')].slice(-3).map(b => b.id)")
    ok(order == ["moreBtn", "settingsBtn", "helpBtn"], f"••• then ⚙ then ? at the right ({order})")
    pg.click("#settingsBtn"); ok(pg.is_visible("#aboutLink"), "About is in Settings"); pg.click("#closeSettings")
    pg.click("#statusPick"); pg.locator("#menu button", has_text="Missing (").click(); pg.wait_for_timeout(200)
    pg.locator("#menu button", has_text="Undecided Duplicates (").first.click(); pg.wait_for_timeout(200)
    ok(pg.evaluate("[...S.statuses].sort().join(',')") == "dup,missing", "two Status filters at once"); pg.mouse.click(5, 5)
    ok("+" in pg.inner_text("#statusPick"), "the Status button names both")
    shown = pg.evaluate("[...S.channels.values()].filter(c => visible(c)).length")
    want = pg.evaluate("[...S.channels.values()].filter(c => !srcOff(c) && (statusMatch(c,'dup') || statusMatch(c,'missing'))).length")
    ok(shown == want and shown > 1, f"shows channels matching either ({shown})")
    pg.evaluate("setStatusFilter('missing')"); pg.wait_for_timeout(200)
    pg.locator("[data-fa=forget]").click(); pg.wait_for_selector("#modalBg.show"); pg.click("#modal [data-ok]"); pg.wait_for_timeout(500)
    ok(missing(pg) == 0, "Status → Missing → Remove clears them")
    n0 = pg.evaluate("S.layout.groups.length"); pg.click("#addGroupBtn"); pg.wait_for_selector("#modalBg.show #gPos"); ok("Add group" in pg.inner_text("#modal h3") and pg.locator("#modal #rAddCustom").count() == 1, "Add group opens the group editor, with rules")
    pg.click("#modal [data-cancel]"); ok(pg.evaluate("S.layout.groups.length") == n0, "cancelling adds nothing")
    pg.click("#addGroupBtn"); pg.fill("#gName", "Zorbing")
    pg.select_option("#rAddList", "names"); pg.fill("#modal [data-addterm]", "Zorb"); pg.press("#modal [data-addterm]", "Enter"); pg.click("#modal [data-ok]"); pg.wait_for_timeout(600)
    pg.keyboard.press("Escape")
    ok(pg.evaluate("S.layout.groups.some(g => g.name === 'Zorbing') && (S.layout.rules || []).some(r => (r.terms || []).includes('Zorb') && S.layout.groups.find(g => g.id === r.group)?.name === 'Zorbing')"), "a group added with a word list keeps its rule")
    ok(pg.locator("#rulesBtn").count() == 0, "no separate Rules button")
    news = pg.evaluate("S.layout.groups.find(g => g.name === 'News').id")
    pg.click(f'.gedit[data-gid="{news}"]'); pg.wait_for_selector("#modalBg.show")
    ok(pg.input_value("#gName") == "News" and pg.locator("#modal .rule").count() > 0, "the group's ✎ opens Edit group: name and rules together")
    pg.fill("#gName", "Newsroom"); pg.select_option("#gSave", "both"); pg.fill("#gColl", "Just News"); pg.click("#modal [data-ok]"); pg.wait_for_timeout(800)
    g = pg.evaluate(f"S.layout.groups.find(g => g.id === '{news}')")
    ok(g["name"] == "Newsroom" and g.get("saveTo") == "both" and g.get("collName") == "Just News", f"Save applies name and where it's saved ({g['name']}, {g.get('saveTo')}, {g.get('collName')})")
    if pg.is_visible("#modalBg.show"): pg.click("#modal [data-cancel]")
    ok(pg.locator("#busy").count() == 1, "Working… indicator exists")
    # a status filter with nothing left stays on and says so (it used to switch itself off)
    pg.evaluate("() => { S.statuses = new Set(['missing']); for (const c of S.channels.values()) if (c.missing) c.missing = false; render(); }")
    ok(pg.evaluate("S.statuses.has('missing')") and "No channels match" in pg.inner_text("#filterBar") and "Missing" in pg.inner_text("#statusPick"), "an empty filter stays on and says no channels match")
    pg.click("#clearFilters")
    # Status menu with a filter on: mark just the shown ones
    pg.evaluate("() => { const r = [...S.channels.values()].find(c => !srcOff(c) && needsReview(c)); S.filter = r.name.toLowerCase(); render(); }")
    shown = pg.evaluate("[...S.channels.values()].filter(c => !srcOff(c) && needsReview(c) && visible(c)).length")
    total = pg.evaluate("[...S.channels.values()].filter(c => !srcOff(c) && needsReview(c)).length")
    pg.click("#statusPick"); t = pg.inner_text("#menu"); pg.keyboard.press("Escape"); pg.mouse.click(5, 5)
    ok(shown >= total or f"Mark the {shown} shown reviewed" in t, f"with a filter on, the menu offers just the {shown} shown (of {total})")
    pg.evaluate("() => { S.filter = ''; render(); }")
    # Status menu: mark everything reviewed in one go
    n0 = pg.evaluate("[...S.channels.values()].filter(c => !srcOff(c) && needsReview(c)).length")
    pg.click("#statusPick"); pg.click('#menu button:has-text("reviewed…")'); pg.click("#modal [data-ok]"); pg.wait_for_timeout(300)
    ok(n0 > 0 and pg.evaluate("[...S.channels.values()].filter(c => !srcOff(c) && needsReview(c)).length") == 0, f"Mark all reviewed clears all {n0} review flags")
    # hover card on an Unsorted channel explains filing
    u = pg.locator(".col.special").first.locator(".ch").first
    if u.count():
        pg.mouse.move(5, 5); u.hover(); u.hover(position={"x": 60, "y": 10})
        try: pg.wait_for_selector("#hovercard", state="visible", timeout=3000)
        except Exception: pass
        t = pg.inner_text("#hovercard")
        ok("Rules suggest" in t or "No rule matched" in t, "an Unsorted channel's card says what the rules make of it")
    # Save with two collections in play: one can be switched off, and the board stays unsaved
    pg.evaluate("() => { if (!S.layout.groups.some(g => saveToOf(g) !== 'main')) { const g = S.layout.groups[1]; setSaveTo(g, 'own'); g.collName = 'Lineup Test News'; } touch(); }"); pg.wait_for_timeout(300)
    ok(pg.is_visible("#extraColls") and "Also saves" in pg.inner_text("#extraColls"), "the header shows a second collection is in play")
    open("/tmp/puts.jsonl", "a").close(); n0 = sum(1 for _ in open("/tmp/puts.jsonl"))
    pg.click("#saveBtn"); pg.wait_for_selector("#modal input[data-save]")
    ok(pg.locator("#modal input[data-save]").count() == 2, "the Save dialog has a switch per collection")
    pg.locator("#modal input[data-save]").nth(1).uncheck()
    ok(pg.inner_text("#modal [data-ok]") == "Save 1 of 2", "the button says how many will be saved")
    pg.click("#modal [data-ok]"); pg.wait_for_timeout(1500)
    puts = [json.loads(l) for l in open("/tmp/puts.jsonl")][n0:]
    ok(len(puts) == 1, f"only the switched-on collection was written ({len(puts)})")
    ok(pg.evaluate("S.dirty") is True, "and you still have unsaved changes")
    # Unsorted at the start of the saved collection
    # Unsorted placed like a group in Arrange groups: first, then after the second group
    pg.click("#arrangeBtn"); pg.wait_for_selector("#modalBg.show")
    ok(pg.locator('.garr[data-id="__unsorted"]').count() == 1, "Arrange groups lists Unsorted")
    pg.click('.garr[data-id="__unsorted"] [data-mv="top"]'); pg.click("#modal [data-ok]"); pg.wait_for_timeout(300)
    plan = pg.evaluate("savePlan().then(() => S.planSections.map(s => s.gid))")
    ok(bool(plan) and plan[0] == "__unsorted", f"…and putting it first puts it first in what gets saved ({plan[:2]})")
    pg.click("#arrangeBtn"); pg.wait_for_selector("#modalBg.show")
    pg.click('.garr[data-id="__unsorted"] [data-mv="down"]'); pg.click('.garr[data-id="__unsorted"] [data-mv="down"]'); pg.click("#modal [data-ok]"); pg.wait_for_timeout(300)
    plan = pg.evaluate("savePlan().then(() => S.planSections.map(s => s.gid))")
    second = pg.evaluate("S.layout.groups[1].id")
    ok(len(plan) > 2 and plan[2] == "__unsorted" and plan[1] == second, f"…or anywhere in between ({plan[:3]})")
    board = pg.evaluate("[...document.querySelectorAll('#board .col')].map(c => c.dataset.gid)")
    ok(board[2] == "__unsorted", f"the board shows Unsorted in the same place ({board[:3]})")
    ok(pg.get_attribute('.col-head[data-gid="__unsorted"]', "draggable") == "true", "its header drags like any group's")
    first = pg.evaluate("document.querySelector('#board .col').dataset.gid")
    pg.locator('.col-head[data-gid="__unsorted"]').drag_to(pg.locator(f'.col[data-gid="{first}"]')); pg.wait_for_timeout(400)
    board = pg.evaluate("[...document.querySelectorAll('#board .col')].map(c => c.dataset.gid)")
    ok(board[0] == "__unsorted" and pg.evaluate("S.layout.unsortedPlace") == "start", f"dragging its header to the front puts it first ({board[:2]})")
    pg.click("#moreBtn"); ok("About Channels Lineup" in pg.inner_text("#menu"), "About is in the ••• menu"); pg.keyboard.press("Escape")
    # a new collection can't take an existing collection's name
    name = pg.evaluate("collName(S.collections[0])")
    pg.select_option("#collSel", "__new"); pg.fill("#modal input[type=text]", name.upper()); pg.click("#modal [data-ok]"); pg.wait_for_timeout(500)
    ok("already a collection called" in pg.inner_text("#toast"), f"a new collection can't reuse the name “{name}”")
    print("errors:", errs); b.close()
