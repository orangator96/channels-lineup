# Backups before save, and restoring one (mock DVR)
import json, urllib.request
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
D = "http://127.0.0.1:18089"
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.select_option("#collSel", "all"); pg.wait_for_timeout(600)  # first run: choose where to save; pg.wait_for_timeout(1500)
    slug = pg.evaluate("S.coll.slug")
    orig = json.loads(urllib.request.urlopen(f"{D}/dvr/collections/channels/{slug}").read())["items"]
    pg.evaluate("async () => { S.dirty = true; await saveToDVR(); }"); pg.wait_for_timeout(800)       # first save: replaces the original
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1200)
    pg.evaluate("async () => { S.dirty = true; await saveToDVR(); }"); pg.wait_for_timeout(800)       # second save: a different order
    pg.evaluate("tool('Managed collections').run()"); pg.wait_for_selector("#modalBg.show"); pg.click(f'[data-versions="{slug}"]'); pg.wait_for_timeout(800)
    n = pg.locator("[data-restore]").count(); ok(n == 2, f"two earlier versions kept ({n})")
    pg.screenshot(path="/tmp/versions.png")
    pg.locator("[data-restore]").nth(1).click(); pg.wait_for_timeout(1200)                           # the oldest = what was there originally
    now = json.loads(urllib.request.urlopen(f"{D}/dvr/collections/channels/{slug}").read())["items"]
    ok([str(x) for x in now] == [str(x) for x in orig], "restore puts the original back on the DVR")
    plan = pg.evaluate("savePlan()"); ok(plan[0]["edited"] is True, "afterwards the app treats it as changed in Channels")
    r = json.loads(urllib.request.urlopen(urllib.request.Request("http://localhost:18090/local/update", method="POST")).read())
    ok(any("changed in Channels" in x for x in r["skipped"]), "and an update leaves it alone")
    print("errors:", errs); b.close()
