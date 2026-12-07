# Event sources set to dynamic: the Events group collapses, moves out are refused (mock DVR)
import json, os
from playwright.sync_api import sync_playwright
def grp(pg,name): return pg.locator(f'.col:has(.name:text-is("{name}")) .nm').all_inner_texts()
def puts():
    return [json.loads(l) for l in open("/tmp/puts.jsonl")] if os.path.exists("/tmp/puts.jsonl") else []
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1600,"height":900})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.select_option("#collSel", "all"); pg.wait_for_timeout(600)  # first run: choose where to save; pg.wait_for_timeout(800)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1200)
    pg.click('#sourcesBtn'); pg.select_option('.srcrow[data-dev="M3U-Events"] .mode', "dynamic"); pg.click("[data-ok]"); pg.wait_for_timeout(200); print("sources confirm:", " ".join(pg.inner_text("#modal").split())[:240] if pg.locator("#modalBg.show").count() else "(none)"); pg.locator("#modalBg.show #modal [data-ok]").click() if pg.locator("#modalBg.show").count() else None; pg.wait_for_timeout(300)
    print("toast:", pg.inner_text("#toast"))
    col=pg.locator('.col:has(.name:text-is("Events"))')
    print("Events col collapsed:", "collapsed" in col.get_attribute("class"), "|", " ".join(col.inner_text().split()))
    pg.click('.col:has(.name:text-is("Events")) .expand'); pg.wait_for_timeout(100)
    print("Events:", grp(pg,"Events"))
    # try moving an event to News
    pg.click('.ch:has(.nm:text-is("Game B"))'); pg.select_option("#moveTo", label="News"); pg.click("#moveBtn"); pg.wait_for_timeout(100)
    print("move refused toast:", pg.inner_text("#toast")[:80], "| Events:", grp(pg,"Events"))

    pg.click("#saveBtn"); print("confirm:", " ".join(pg.inner_text("#modal").split())[:220]); pg.click("[data-ok]"); pg.wait_for_timeout(800)
    print("toast:", pg.inner_text("#toast"))
    for x in puts(): print("  PUT", x["slug"], [i for i in x["items"] if i.startswith("ev-")], len(x["items"]))
    os.remove("/tmp/puts.jsonl")
    json.dump(["Game B","Game D"],open("/tmp/events.json","w"))
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1300)
    print("after event churn: toast:", pg.inner_text("#toast")[:90], "| new chip:", ("need review" in pg.inner_text("#statusPick").lower()))
    pass
    print("Events:", grp(pg,"Events"), "| missing badges:", pg.locator('.badge:text-is("missing")').count())
    pg.click("#saveBtn"); pg.click("[data-ok]"); pg.wait_for_timeout(800)
    for x in puts(): print("  PUT", x["slug"], [i for i in x["items"] if i.startswith("ev-")], len(x["items"]))
    print("errors:", errs); b.close()
