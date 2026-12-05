# New channels: the needs-review chip, the new-only view, reviewed by moving (mock DVR)
import json
from playwright.sync_api import sync_playwright
def cols(pg):
    for col in pg.locator(".col:not(.addcol)").all():
        t=col.locator(".ch").all_inner_texts()
        t=[" ".join(x.split()) for x in t]
        if t: print("  ",col.locator(".name").inner_text(), "|", "; ".join(t))
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1500,"height":850})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m: m.type=="error" and errs.append(m.text))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(600)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1200)
    print("first run new chip visible:", ("need review" in pg.inner_text("#statusPick").lower()))
    json.dump({"remove":["MTV"],"add":[{"ID":"foxnewsnow","GuideNumber":"105.5","GuideName":"Fox News Now","Station":"1"},{"ID":"zany","GuideNumber":"199","GuideName":"Zany Unknown","Station":"2"}]},open("/tmp/extra.json","w"))
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1200)
    print("toast:", pg.inner_text("#toast"))
    print("chip:", pg.inner_text("#statusPick"))
    pg.evaluate("() => { S.status = S.status ? '' : 'review'; render(); }"); pg.wait_for_timeout(200); print("new-only view:"); cols(pg)
    # moving the unsorted one reviews it
    pg.click('.ch:has(.nm:text-is("Zany Unknown"))'); pg.select_option("#moveTo", label="Entertainment"); pg.click("#moveBtn"); pg.wait_for_timeout(200)
    print("chip after move:", pg.inner_text("#statusPick"))
    pg.evaluate("() => { S.status = S.status ? '' : 'review'; render(); }"); pg.wait_for_timeout(100)
    print("News:", pg.locator('.col:has(.name:text-is("News")) .nm').all_inner_texts())
    pg.wait_for_timeout(600); pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1000)
    print("after 2nd reload chip:", pg.inner_text("#statusPick") if ("need review" in pg.inner_text("#statusPick").lower()) else "(hidden)", "| toast:", pg.inner_text("#toast")[:80])
    print("errors:", errs); b.close()
