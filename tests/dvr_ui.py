# DVR address from Settings; the error screen offers it too; About shows the build
import json, os, urllib.request
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector("#dvrFix", timeout=20000)   # started pointing at nothing
    ok("Can't reach your Channels DVR" in pg.inner_text("#board") and pg.locator("#dvrFix").count() == 1, "error screen asks for the address")
    pg.fill("#dvrFix", "127.0.0.1:9"); pg.click("#dvrFixBtn"); pg.wait_for_timeout(1500)
    ok(pg.locator(".toast").last.inner_text().startswith("No Channels DVR answered"), "a wrong address is refused, nothing saved")
    pg.fill("#dvrFix", "127.0.0.1:18089"); pg.click("#dvrFixBtn"); pg.wait_for_selector(".ch", timeout=20000)
    st = json.load(open("/tmp/ld/lineup_state.json")); ok(st.get("dvr") == "127.0.0.1:18089", "the right one connects and is remembered")
    pg.click("#settingsBtn"); pg.wait_for_timeout(300); print("  settings:", pg.inner_text("#dvrInfo"))
    ok("Set here" in pg.inner_text("#dvrInfo"), "Settings says where the address comes from")
    pg.click("#aboutLink"); pg.wait_for_selector("#modalBg.show"); txt = pg.inner_text("#modal")
    ok("Written by Claude" in txt and "0.1.0" in txt, "About shows version and credit"); print("  about:", " | ".join(l for l in txt.split("\n") if l.strip())[:300])
    pg.screenshot(path="/tmp/about.png")
    print("errors:", errs); b.close()
