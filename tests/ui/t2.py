# Auto-file on a fresh lineup: every channel lands in a group (mock DVR)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1500,"height":850})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("console",lambda m: m.type in("error","warning") and errs.append(m.text))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(300)
    print("toast:", pg.inner_text("#toast"))
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(300)
    print("toast:", pg.inner_text("#toast"))
    for col in pg.locator(".col:not(.addcol)").all():
        t=col.locator(".nm").all_inner_texts()
        if t: print(col.locator(".name").inner_text(), "|", ", ".join(t))
    print("errors:", errs); b.close()
