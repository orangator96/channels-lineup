# Sources dialog: fits the window, filters, sets a source to dynamic (mock DVR)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1280,"height":760})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1500)
    pg.click('#sourcesBtn'); pg.select_option('.srcrow[data-dev="M3U-Events"] .mode',"dynamic"); pg.wait_for_timeout(200)
    bb=pg.locator("#modal").bounding_box(); print("modal box:", bb, "fits:", bb["y"]>=0 and bb["y"]+bb["height"]<=760)
    print("apply visible:", pg.locator("#modal [data-ok]").is_visible())
    pg.screenshot(path="/tmp/shot3.png")
    pg.fill("#modal .srcfilter","events"); pg.wait_for_timeout(100)
    print("rows shown after filter:", sum(1 for r in pg.locator(".srcrow").all() if r.is_visible()))
    pg.click("#modal [data-ok]"); pg.wait_for_timeout(200); print("sources confirm:", " ".join(pg.inner_text("#modal").split())[:240] if pg.locator("#modalBg.show").count() else "(none)"); pg.locator("#modalBg.show #modal [data-ok]").click() if pg.locator("#modalBg.show").count() else None; pg.wait_for_timeout(200); print("toast:", pg.inner_text("#toast"))
    print("errors:", errs); b.close()
