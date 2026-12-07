# Sorting a group, channel numbers, moving to the bottom, hiding a source (mock DVR)
import json
from playwright.sync_api import sync_playwright
def grp(pg,name): return pg.locator(f'.col:has(.name:text-is("{name}")) .nm').all_inner_texts()
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1600,"height":900})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.select_option("#collSel", "all"); pg.wait_for_timeout(600)  # first run: choose where to save; pg.wait_for_timeout(700)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1200)
    print("News:", grp(pg,"News"))
    # sort menu
    pg.click('.col:has(.name:text-is("News")) .colsort'); pg.click('#menu button:text-is("Name (Z–A)")'); pg.wait_for_timeout(100)
    print("News Z-A:", grp(pg,"News"))
    # numbering
    col='.col:has(.name:text-is("News"))'
    pg.click(col + " .colsort"); pg.click('#menu button:has-text("typing numbers")'); pg.wait_for_timeout(200)
    print(("PASS" if pg.locator(".ord").count() == pg.locator(col + " .ord").count() > 0 else "FAIL") + " only the chosen group gets number boxes")
    print("nums:", [i.input_value() for i in pg.locator(col+" .ord").all()])
    inputs=pg.locator(col+" .ord")
    inputs.nth(2).fill("5"); inputs.nth(0).fill("35"); inputs.nth(1).fill("abc")
    pg.click(col + ' [data-act="applynums"]'); pg.wait_for_timeout(200)
    print("after my numbers:", grp(pg,"News"), "| toast:", pg.inner_text("#toast"))
    pg.screenshot(path="/tmp/shot5.png", clip={"x":0,"y":140,"width":1600,"height":260})
    print(("PASS" if pg.locator(".ord").count() == 0 else "FAIL") + " Apply order sorts and hides the boxes")
    # top/bottom
    pg.click(col+' .ch:has(.nm:text-is("Quirky TV"))'); pg.click("#toBottom"); pg.wait_for_timeout(100)
    print("Quirky to bottom:", grp(pg,"News"))
    # sources exclusion
    pg.click('#sourcesBtn'); pg.select_option('.srcrow[data-dev="M3U-Pluto"] .mode', "exclude"); pg.click("[data-ok]"); pg.wait_for_timeout(200); print("sources confirm:", " ".join(pg.inner_text("#modal").split())[:240] if pg.locator("#modalBg.show").count() else "(none)"); pg.locator("#modalBg.show #modal [data-ok]").click() if pg.locator("#modalBg.show").count() else None; pg.wait_for_timeout(200)
    print("News w/o Pluto:", grp(pg,"News"), "| toast:", pg.inner_text("#toast"))
    pg.click("#saveBtn"); pg.click("[data-ok]"); pg.wait_for_timeout(500)
    items=json.load(open("/tmp/last_put.json"))["items"]; print("pluto saved:", [k for k in items if k.startswith("pluto")], "| news order in save:", [k for k in items if k in ("cnn","msnbc","iptv-3","pluto1")])
    pg.click('#sourcesBtn'); pg.select_option('.srcrow[data-dev="M3U-Pluto"] .mode', "include"); pg.click("[data-ok]"); pg.wait_for_timeout(200); print("sources confirm:", " ".join(pg.inner_text("#modal").split())[:240] if pg.locator("#modalBg.show").count() else "(none)"); pg.locator("#modalBg.show #modal [data-ok]").click() if pg.locator("#modalBg.show").count() else None; pg.wait_for_timeout(200)
    print("News restored:", grp(pg,"News"))
    pg.screenshot(path="/tmp/shot2.png")
    print("why ESPN:", pg.locator('.ch:has(.nm:text-is("ESPN"))').get_attribute("title"))
    print("why WCBS:", pg.locator('.ch:has(.nm:text-is("WCBS"))').first.get_attribute("title"))
    print("dup CNN:", pg.locator('.ch:has(.nm:text-is("CNN"))').first.get_attribute("title"))
    print("errors:", errs); b.close()
