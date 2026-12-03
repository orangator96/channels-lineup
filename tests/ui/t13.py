import json, urllib.request
from playwright.sync_api import sync_playwright
DVR="http://127.0.0.1:18089"
def dvr(method, path, body=None):
    r=urllib.request.Request(DVR+path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={"Content-Type":"application/json"})
    return json.load(urllib.request.urlopen(r))
def colls(): return {c["slug"]:(c["name"],len(c["items"])) for c in dvr("GET","/dvr/collections/channels")}
def colmenu(pg, name, item):
    pg.click(f'.col:has(.name:text-is("{name}")) .colmenu'); pg.click(f'#menu button:has-text("{item}")'); pg.wait_for_timeout(150)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1600,"height":900})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.select_option("#collSel", "all"); pg.wait_for_timeout(600)  # first run: choose where to save; pg.wait_for_timeout(900)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1300)
    colmenu(pg,"News","Save to both")
    colmenu(pg,"Sports","Save to a separate collection only")
    pg.click('#sourcesBtn'); pg.select_option('.srcrow[data-dev="M3U-Events"] .mode',"dynamic"); pg.click("[data-ok]"); pg.wait_for_timeout(300)
    print("News sub:", pg.locator('.col:has(.name:text-is("News")) .col-sub').inner_text())
    pg.click("#saveBtn"); pg.wait_for_selector("#modalBg.show"); print("confirm 1:", " | ".join(x.strip() for x in pg.inner_text("#modal").split("\n") if x.strip()))
    pg.click("[data-ok]"); pg.wait_for_timeout(900); print("toast:", pg.inner_text("#toast"))
    c=colls(); print("DVR collections:", c)
    allitems=dvr("GET","/dvr/collections/channels/all")["items"]; print("All has sports? ", "espn" in allitems, "| All has news?", "cnn" in allitems)
    # someone edits News in Channels, deletes Events
    news=dvr("GET","/dvr/collections/channels/news"); news["items"]=news["items"][::-1]; dvr("PUT","/dvr/collections/channels/news",news)
    dvr("DELETE","/dvr/collections/channels/events")
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1500)
    print("load toast:", pg.inner_text("#toast"))
    print("Events sub:", pg.locator('.col:has(.name:text-is("Events")) .col-sub').inner_text())
    pg.click("#saveBtn"); pg.wait_for_selector("#modalBg.show"); print("confirm 2:", " | ".join(x.strip() for x in pg.inner_text("#modal").split("\n") if x.strip()))
    pg.click("[data-ok]"); pg.wait_for_timeout(900); print("after save 2:", colls())
    colmenu(pg,"Events","Recreate")
    pg.click("#managedBtn"); pg.wait_for_selector("#modalBg.show")
    print("managed:", " | ".join(x.strip() for x in pg.inner_text("#modal").split("\n") if x.strip())); pg.click("[data-ok]")
    pg.click("#saveBtn"); pg.wait_for_selector("#modalBg.show"); pg.click("[data-ok]"); pg.wait_for_timeout(900); print("after recreate:", colls())
    print("errors:", errs); b.close()
