# Auto-file preview: untick to leave a channel; re-file every channel; declines remembered (mock DVR)
from playwright.sync_api import sync_playwright
def grp(pg,n): return pg.locator(f'.col:has(.name:text-is("{n}")) .nm').all_inner_texts()
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1400,"height":900}); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1000)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector("#modalBg.show")
    print("preview:", pg.inner_text("#pCount"), "|", [" ".join(x.split()) for x in pg.locator("#modal .srcrow .sub").all_inner_texts()][:3])
    pg.uncheck('#modal .srcrow:has-text("MeTV") input'); pg.click("#modal [data-ok]"); pg.wait_for_timeout(200)
    print("toast:", pg.inner_text("#toast")); print("MeTV still Unsorted:", "MeTV" in grp(pg,"Unsorted"))
    # manual move, then re-file every channel: it proposes moving it back, ticked; MeTV comes back unticked as declined
    pg.click('.ch:has(.nm:text-is("ESPN"))'); pg.select_option("#moveTo", label="News"); pg.click("#moveBtn"); pg.wait_for_timeout(100)
    pg.click("#moreBtn"); pg.click('#menu button:has-text("Re-file every channel")'); pg.wait_for_selector("#modalBg.show")
    rows=[" ".join(x.split()) for x in pg.locator("#modal .srcrow").all_inner_texts()]
    print("re-file rows:", rows)
    print("checked states:", pg.evaluate("() => [...document.querySelectorAll('#modal .srcrow')].map(r => r.innerText.split('\\n')[0] + '=' + r.querySelector('input').checked)"))
    pg.click("#modal [data-cancel]")
    print("ESPN unchanged (cancel):", "ESPN" in grp(pg,"News"))
    print("unpin button gone:", pg.locator("#unpinSel").count() == 0)
    print("errors:", errs); b.close()
