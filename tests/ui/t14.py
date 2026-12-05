# Default groups and filing (locals, classic TV, kids); the channel card; duplicate badge (mock DVR)
from playwright.sync_api import sync_playwright
def grp(pg,name): return pg.locator(f'.col:has(.name:text-is("{name}")) .nm').all_inner_texts()
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1600,"height":900})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(900)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1300)
    print("groups:", pg.locator(".col-head .name").all_inner_texts())
    print("Local Stations:", grp(pg,"Local Stations")); print("Classic TV:", grp(pg,"Classic TV")); print("Kids:", grp(pg,"Kids & Family"))
    # hover card
    row=pg.locator('.ch:has(.nm:text-is("MeTV"))').first; row.scroll_into_view_if_needed(); pg.wait_for_timeout(200); bb=row.bounding_box()
    pg.mouse.move(bb["x"]+58, bb["y"]+8); pg.mouse.move(bb["x"]+60, bb["y"]+8); pg.wait_for_timeout(800)
    hc=pg.locator("#hovercard"); hb=hc.bounding_box()
    print("card:", " | ".join(x for x in hc.inner_text().split("\n") if x.strip()), "| offset from mouse:", round(hb["x"]-(bb["x"]+60)), round(hb["y"]-(bb["y"]+8)))
    # dup badge clickable even while card might show
    d=pg.locator('.dupbtn').first; d.scroll_into_view_if_needed(); db=d.bounding_box(); pg.mouse.move(db["x"]+3, db["y"]+3); pg.wait_for_timeout(800)
    print("card hidden over badge:", not hc.is_visible()); d.click(); pg.wait_for_timeout(150); print("dup dialog open:", pg.is_visible("#modalBg.show")); pg.click("#modal [data-cancel]")
    # needs review
    print("review chip:", pg.inner_text("#statusPick"))
    pg.evaluate("() => { S.status = S.status ? '' : 'review'; render(); }"); pg.wait_for_timeout(150); print("review-only rows:", pg.locator(".ch").count())
    first=pg.locator(".ch").first; first.locator(".nm").click(); pg.click("#reviewSel"); pg.wait_for_timeout(150); print("after marking one:", pg.inner_text("#statusPick"))
    pg.evaluate("() => { S.status = S.status ? '' : 'review'; render(); }")
    # rename group, re-file: no new group created
    pg.dblclick('.col-head .name:text-is("Local Stations")'); pg.fill("#modal input","Broadcast"); pg.click("[data-ok]"); pg.wait_for_timeout(100)
    pg.click("#moreBtn"); pg.click('#menu button:has-text("Re-file every channel")'); pg.wait_for_timeout(600); print('re-file toast:', pg.inner_text('#toast'));
    (pg.click('#modal [data-ok]') if pg.is_visible('#modalBg.show') else None); pg.wait_for_timeout(600)
    names=pg.locator(".col-head .name").all_inner_texts(); print("after rename+refile groups:", names)
    print("Broadcast:", grp(pg,"Broadcast"))
    print("errors:", errs); b.close()
