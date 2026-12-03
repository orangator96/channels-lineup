# Live-testing fixes: stale-channel banner, combined Status filters, toolbar + Group / Rules…, About in •••,
# Channels' merge_mode setting, labels like "HD" never becoming groups
import json, os, sys, importlib.util
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
spec = importlib.util.spec_from_file_location("cl", os.path.join(os.path.dirname(__file__), "..", "channels_lineup.py")); cl = importlib.util.module_from_spec(spec); spec.loader.exec_module(cl)
ok(all(cl.GENERIC_PLAYLIST.match(x) for x in ("HD", "hd", "4K", "UHD", "General", "Uncategorized")) and not cl.GENERIC_PLAYLIST.match("Sports"), "quality tags and catch-alls are generic")
class Snap: pass
sn = Snap(); sn.dvr = ""; sn.devices = [{"DeviceID": "M3U-A"}, {"DeviceID": "M3U-B"}]; sn.prio = {}; sn.hidden_uids = set(); sn.stack_found = None
mk = lambda u, d, g, n: {"uid": u, "deviceId": d, "m3uGroup": g, "name": n, "number": "1", "hdhr": False, "missing": False, "key": u, "categories": [], "m3uGenres": "", "raw": {}, "callsign": "", "hd": True, "favorite": False}
sn.ch = {f"M3U-A|{i}": mk(f"M3U-A|{i}", "M3U-A", "Feed", f"Show {i}") for i in range(6)}
sn.ch.update({f"M3U-B|{i}": mk(f"M3U-B|{i}", "M3U-B", ["Anime", "Cooking"][i % 2], f"Other {i}") for i in range(6)})
lu = cl.Lineup(sn, None)
ok(("M3U-A", "Feed") in lu.rules.vague and not any(d == "M3U-B" for d, _ in lu.rules.vague), "a label every channel of a source has is not a category")
g = lu.rules.guess(sn.ch["M3U-A|0"]) if hasattr(lu.rules, "guess") else None
print("  guess for a whole-source label:", g)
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
