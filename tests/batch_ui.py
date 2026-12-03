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
console.log(JSON.stringify({ generic, vagueA: vague.some(([d, g]) => d === 'M3U-A' && g === 'Feed'), vagueB: vague.some(([d]) => d === 'M3U-B'), guessA: lu.guess(sn.ch.get('M3U-A|0')), guessB: lu.guess(sn.ch.get('M3U-B|0')) }));
"""], capture_output=True, text=True, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
r = json.loads(js.stdout or "{}") if js.returncode == 0 else {}
if js.returncode: print(js.stderr)
ok(r.get("generic"), "quality tags and catch-alls are generic")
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
    order = pg.evaluate("[...document.querySelectorAll('.tgroup button')].slice(-3).map(b => b.id)")
    ok(order == ["moreBtn", "settingsBtn", "helpBtn"], f"••• then ⚙ then ? at the right ({order})")
    pg.click("#moreBtn"); ok("About Channels Lineup" in pg.inner_text("#menu"), "About is in the ••• menu"); pg.keyboard.press("Escape"); pg.mouse.click(5, 5)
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
    pg.click("#addGroupBtn"); pg.wait_for_selector("#modalBg.show"); ok(True, "+ Group opens the add-group dialog"); pg.click("#modal [data-cancel]")
    ok(pg.locator("#rulesBtn").count() == 0, "no separate Rules button")
    news = pg.evaluate("S.layout.groups.find(g => g.name === 'News').id")
    pg.click(f'.gedit[data-gid="{news}"]'); pg.wait_for_selector("#modalBg.show")
    ok(pg.input_value("#gName") == "News" and pg.locator("#modal .rule").count() > 0, "the group's ✎ opens Edit group: name and rules together")
    pg.fill("#gName", "Newsroom"); pg.select_option("#gSave", "both"); pg.fill("#gColl", "Just News"); pg.click("#modal [data-ok]"); pg.wait_for_timeout(800)
    g = pg.evaluate(f"S.layout.groups.find(g => g.id === '{news}')")
    ok(g["name"] == "Newsroom" and g.get("saveTo") == "both" and g.get("collName") == "Just News", f"Save applies name and where it's saved ({g['name']}, {g.get('saveTo')}, {g.get('collName')})")
    if pg.is_visible("#modalBg.show"): pg.click("#modal [data-cancel]")
    ok(pg.locator("#busy").count() == 1, "Working… indicator exists")
    print("errors:", errs); b.close()
