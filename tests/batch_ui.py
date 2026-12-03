# Live-testing fixes: stale-channel banner, combined Status filters, toolbar + Group / Rules…, About in •••,
# Channels' merge_mode setting, labels like "HD" never becoming groups
import json, os, sys, importlib.util
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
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
    ok(pg.is_visible("#banner") and "no longer on the DVR" in pg.inner_text("#banner"), "banner offers to remove channels no longer on the DVR")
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
    pg.click("#banner button.primary"); pg.wait_for_timeout(500); ok(not pg.is_visible("#banner") and pg.locator(".ch.missing").count() == 0, "Remove clears them")
    pg.click("#addGroupBtn"); pg.wait_for_selector("#modalBg.show"); ok(True, "+ Group opens the add-group dialog"); pg.click("#modal [data-cancel]")
    pg.click("#rulesBtn"); ok("RULES FOR WHICH GROUP" in pg.inner_text("#menu"), "Rules… lists the groups"); pg.locator("#menu button", has_text="News").first.click()
    pg.wait_for_selector("#modalBg.show"); ok("News" in pg.inner_text("#modal"), "and opens that group's rules"); pg.click("#modal [data-cancel]")
    ok(pg.locator("#busy").count() == 1, "Working… indicator exists")
    print("errors:", errs); b.close()
