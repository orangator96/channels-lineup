# Basics: auto-file, drag to reorder, move with the selection bar, save to the DVR (mock DVR)
import json
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1500,"height":850})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m: m.type=="error" and errs.append(m.text))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.select_option("#collSel", "all"); pg.wait_for_timeout(500)
    print("unsorted", pg.locator('.list[data-gid="__unsorted"] .ch').count())
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(300)
    for col in pg.locator(".col:not(.addcol)").all():
        print(col.locator(".name").inner_text(), "|", ", ".join(col.locator(".nm").all_inner_texts()))
    # drag MSNBC above CNN within News
    src=pg.locator('.ch:has(.nm:text-is("MSNBC"))'); dst=pg.locator('.col:has(.name:text-is("News")) .ch').first
    src.drag_to(dst, target_position={"x":20,"y":3}); pg.wait_for_timeout(200)
    print("News after drag:", pg.locator('.col:has(.name:text-is("News")) .nm').all_inner_texts())
    # move Some Random to Entertainment via select bar
    pg.click('.ch:has(.nm:text-is("Some Random"))'); pg.select_option("#moveTo", label="Entertainment"); pg.click("#moveBtn")
    pg.click("#saveBtn"); pg.click("[data-ok]"); pg.wait_for_timeout(600)
    print("toast:", pg.inner_text("#toast"))
    print("PUT:", open("/tmp/last_put.json").read())
    pg.screenshot(path="/tmp/shot.png")
    print("errors:", errs)
    b.close()
