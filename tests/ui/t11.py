# Duplicate dialog: keep a copy, not a duplicate; the server refuses writes to DVR settings (mock DVR)
import json, urllib.request
from playwright.sync_api import sync_playwright
def grp(pg,name): return [" ".join(x.split()) for x in pg.locator(f'.col:has(.name:text-is("{name}")) .ch').all_inner_texts()]
try:
    urllib.request.urlopen(urllib.request.Request("http://localhost:18090/settings", data=b"{}", method="PUT")); print("PUT settings allowed?!")
except Exception as e: print("PUT /settings refused:", e)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1500,"height":900})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.select_option("#collSel", "all"); pg.wait_for_timeout(900)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1300)
    print("News:", [x.split(" ")[1] for x in grp(pg,"News")])
    pg.click('.col:has(.name:text-is("News")) .ch:has(.nm:text-is("CNN")) .dupbtn'); pg.wait_for_selector("#modalBg.show")
    print("dialog:", " | ".join(x.strip() for x in pg.inner_text("#modal").split("\n") if x.strip())[:700])
    pg.screenshot(path="/tmp/dupdlg.png")
    pg.click('#modal [data-keep="M3U-Pluto|pluto1"]'); pg.wait_for_timeout(200)
    print("after keeping Pluto:", grp(pg,"News"), "| Excluded:", grp(pg,"Excluded"))
    pg.click('.col:has(.name:text-is("Excluded")) .ch:has(.nm:text-is("CNN")) .dupbtn'); pg.wait_for_selector("#modalBg.show")
    pg.click('#modal [data-notdup="TVE-Comcast|cnn"]'); pg.wait_for_timeout(200)
    print("after not-a-dup:", grp(pg,"News"))
    pg.click("#saveBtn"); pg.click("[data-ok]"); pg.wait_for_timeout(600)
    items=json.load(open("/tmp/last_put.json"))["items"]; print("saved has both CNNs:", "cnn" in items and "pluto1" in items)
    # weak (name-only) evidence: CBS 2010 IPTV vs ... and strong: CBS HD/CBS same station
    pg.evaluate("() => { const c=[...S.channels.values()].find(c=>c.name==='CBS HD'); openDupDialog(c.uid); }"); pg.wait_for_selector("#modalBg.show")
    print("CBS dialog:", " | ".join(x.strip() for x in pg.inner_text("#modal").split("\n") if x.strip())[:260])
    print("errors:", errs); b.close()
