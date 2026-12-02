# In-app help: the guide renders, every ? link lands on its section
import re
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
src = open(__file__.replace("tests/help_ui.py", "src/ui.html")).read()
slugs = sorted(set(re.findall(r'(?:data-help="|helpLink\(")([a-z0-9-]+)"', src)) - {"top"})
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1000)
    pg.click("#helpBtn"); pg.wait_for_selector("#help.show #helpBody h2")
    toc = pg.locator("#helpToc option").count() - 1; ok(toc >= 10, f"contents lists {toc} sections")
    for sl in slugs:
        ok(pg.locator(f"#help-{sl}").count() == 1, f"link “{sl}” has a section")
    ok(pg.locator("#helpBody table").count() >= 2 and pg.locator("#helpBody li").count() > 40, "tables and lists render")
    pg.click("#closeHelp")
    # context link from a dialog: Rules… → ? → Rules section, help above the dialog
    pg.click('.col:has(.name:text-is("News")) .colmenu'); pg.click('#menu button:has-text("Rules…")'); pg.wait_for_selector("#modalBg.show")
    pg.click('#modal .helpq'); pg.wait_for_timeout(600)
    top = pg.evaluate("document.getElementById('help-rules').getBoundingClientRect().top")
    ok(pg.is_visible("#help.show") and 0 <= top < 200, f"Rules ? opens help at Rules (top {round(top)})")
    ok(pg.evaluate("document.elementFromPoint(1200, 400).closest('#help') !== null"), "help is above the dialog")
    pg.screenshot(path="/home/claude/help.png")
    pg.click('#helpBody a[data-help="getting-started"]') if pg.locator('#helpBody a[data-help="getting-started"]').count() else None
    print("errors:", errs); b.close()
