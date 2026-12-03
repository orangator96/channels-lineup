# First run with no DVR address anywhere: the page asks for it, nothing else breaks
import json
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".setup #dvrFix", timeout=20000)
    ok("Welcome to Channels Lineup" in pg.inner_text("#board"), "first run shows the setup screen")
    ok(pg.evaluate("document.body.classList.contains('nochrome')") and not pg.is_visible("#saveBtn") and not pg.is_visible(".toolbar"), "only the welcome card: no toolbar or Save yet")
    ok(pg.evaluate("document.activeElement.id") == "dvrFix", "the address box has focus")
    pg.click("#settingsBtn"); pg.wait_for_timeout(300)
    ok(pg.inner_text("#dvrInfo") == "Not set yet.", "Settings says it's not set"); pg.click("#closeSettings")
    pg.click("#dvrFixBtn"); pg.wait_for_timeout(500)
    ok("Enter your Channels DVR" in pg.locator(".toast").last.inner_text(), "an empty address is refused")
    pg.fill("#dvrFix", "127.0.0.1:18089"); pg.press("#dvrFix", "Enter"); pg.wait_for_selector(".ch", timeout=20000)
    st = json.load(open("/tmp/ld/lineup_state.json")); ok(st.get("dvr") == "127.0.0.1:18089", "Enter connects and remembers it")
    ok(pg.is_visible("#saveBtn") and pg.is_visible(".toolbar"), "once connected the toolbar appears")
    pg.reload(); pg.wait_for_selector(".ch", timeout=20000); ok(True, "after a reload it goes straight to the channels")
    print("errors:", errs); b.close()
