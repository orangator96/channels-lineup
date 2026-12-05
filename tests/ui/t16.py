# Data panel, right-click menu, Move to, adding a group, Jump to group, compact columns (mock DVR)
from playwright.sync_api import sync_playwright
def grp(pg,n): return pg.locator(f'.col:has(.name:text-is("{n}")) .nm').all_inner_texts()
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1440,"height":860}); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1500)
    pg.click("#dataBtn"); print("data panel:", pg.inner_text("#dataPanel").replace("\n"," | ")[:120]); pg.click("#dataBtn")
    print("inbox button:", pg.inner_text('[data-act="autofile"]'))
    pg.screenshot(path="/tmp/ui4.png")
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1300)
    # right-click menu
    pg.click('.ch:has(.nm:text-is("ESPN2"))', button="right"); pg.wait_for_timeout(150)
    print("context menu:", [x for x in pg.inner_text("#menu").split("\n") if x.strip()])
    pg.click('#menu button:has-text("Move to")'); pg.click('#menu button:text-is("News")'); pg.wait_for_timeout(150)
    print("News now:", grp(pg,"News"))
    # add group column
    pg.click("#addGroupBtn"); pg.fill("#gName","Outdoors"); pg.click("[data-ok]"); pg.wait_for_timeout(200)
    print("last group:", pg.locator(".col-head .name").all_inner_texts()[-2])
    # jump + settings compact
    pg.select_option("#jumpSel", label="Religious (0)"); pg.wait_for_timeout(600)
    pg.click("#settingsBtn"); pg.check("#compactCols"); pg.click("#closeSettings"); pg.wait_for_timeout(200)
    print("compact:", "compact" in pg.get_attribute("#board","class"), "| col width:", round(pg.locator(".col:not(.addcol)").first.bounding_box()["width"]))
    pg.evaluate("() => { S.status = S.status ? '' : 'review'; render(); }"); print("review actions visible:", pg.is_visible("#rvActions"), "| more menu:", end=" "); pg.evaluate("() => { S.status = S.status ? '' : 'review'; render(); }"); pg.click("#moreBtn"); print([x for x in pg.inner_text("#menu").split("\n") if x.strip()])
    pg.mouse.click(5,5); pg.wait_for_timeout(100)
    pg.screenshot(path="/tmp/ui5.png")
    print("errors:", errs); b.close()
