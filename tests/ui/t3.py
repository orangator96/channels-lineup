# Guide status, a reference playlist added from Sources, auto-file with it, tooltips after a reload (mock DVR)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1500,"height":850})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m: m.type=="error" and errs.append(m.text))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(500)
    print("guide:", pg.inner_text("#guideStatus"))
    pg.click('#sourcesBtn'); pg.click('#modal summary'); pg.click("#srcRef")
    pg.fill("#modal input","http://127.0.0.1:18089/ref.m3u"); pg.click("[data-ok]"); pg.wait_for_timeout(500)
    print("toast:", pg.inner_text("#toast"))
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(500)
    print("toast:", pg.inner_text("#toast"))
    for col in pg.locator(".col:not(.addcol)").all():
        t=col.locator(".nm").all_inner_texts()
        if t: print(col.locator(".name").inner_text(), "|", ", ".join(t))
    print("tooltip:", pg.locator('.ch:has(.nm:text-is("QQQ"))').get_attribute("title"))
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(500)
    print("after reload xyz tooltip:", pg.locator('.ch:has(.nm:text-is("XYZ Network"))').get_attribute("title"))
    print("errors:", errs); b.close()
