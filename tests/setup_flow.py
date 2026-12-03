# First-run setup: sources (event feeds suggested as dynamic), then where to save, then Auto-file
import json, urllib.request
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
colls = lambda: {c["slug"]: c["name"] for c in json.load(urllib.request.urlopen("http://127.0.0.1:18089/dvr/collections/channels"))}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector("#modalBg.show .steps", timeout=20000)
    ok(pg.inner_text("#modal .steps .st.on").strip().endswith("Sources"), "setup opens with sources")
    ok(pg.input_value('.srcrow[data-dev="M3U-Events"] .mode') == "dynamic", "the events source is suggested as dynamic")
    ok(pg.input_value('.srcrow[data-dev="1053C0CA"] .mode') == "include", "an antenna isn't")
    pg.click("#modal [data-ok]"); pg.wait_for_selector('#modal h3:has-text("Where should your lineup be saved")')
    ok(pg.inner_text("#modal .steps .st.on").strip().endswith("Save to"), "then where to save")
    pg.fill("#newName", "My Lineup"); pg.click("#modal [data-ok]")
    pg.wait_for_selector('#modal h3:has-text("Auto-file")', timeout=15000)
    ok("My Lineup" in colls().values(), "a new collection was created on the DVR")
    ok(pg.evaluate("S.layout.collectionName") == "My Lineup", "and chosen")
    ok(pg.locator("#modal input[data-i]").count() > 5, "then Auto-file proposes moves")
    pg.click("#modal [data-ok]"); pg.wait_for_timeout(800)
    ok(pg.evaluate("Object.keys(S.layout.dynamicSources || {})") == ["M3U-Events"], "events source is dynamic")
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1000)
    ok(not pg.is_visible("#modalBg.show"), "setup doesn't come back on the next visit")
    print("errors:", errs); b.close()
