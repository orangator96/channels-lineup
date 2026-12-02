# Timings at scale (run against tests/big_dvr.py --channels N). Prints seconds per step.
import json, sys, time, urllib.request
from playwright.sync_api import sync_playwright
B = "http://localhost:18090"
def call(path, body=None, method=None):
    t = time.time()
    req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode(), method=method or ("POST" if body is not None else "GET"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.loads(r.read() or b"null")
    return out, time.time() - t
T = {}
r, T["server: read every channel (snapshot)"] = call("/local/engine/channels?reload=1"); n = len(r["channels"])
r, T["server: open layout (new/missing, match)"] = call("/local/engine/open", {})
r, T["server: guide data (first time, XMLTV)"] = call("/local/engine/guide")
L = json.load(open("/tmp/ld/channels_layout.json")); un = L["members"]["__unsorted"]
r, T["server: propose filing for every channel"] = call("/local/engine/propose", {"uids": un}); items = r["items"]
r, T["server: apply all proposals"] = call("/local/engine/apply", {"ticked": items, "unticked": []})
L = json.load(open("/tmp/ld/channels_layout.json")); g = L["groups"][1]
rules = [x for x in L["rules"] if x["group"] == g["id"]] + [{"kind": "custom", "when": "all", "conds": [{"field": "name", "value": "Golf"}]}]
r, T["server: rules preview (one edit)"] = call("/local/engine/rules-preview", {"gid": g["id"], "rules": rules}); moves = len(r["items"])
r, T["server: save plan"] = call("/local/engine/plan", {})
r, T["server: save to DVR"] = call("/local/engine/save", {}); saved = r["done"]
r, T["server: scheduled update, nothing changed"] = call("/local/update", {}, "POST"); upd = r["summary"]
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1600, "height": 1000}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    t = time.time(); pg.goto(B); pg.wait_for_selector(".ch", timeout=300000); T["page: open until channels show"] = time.time() - t
    t = time.time(); pg.evaluate("async () => { await guidePromise; }"); T["page: …until guide data is in"] = time.time() - t
    t = time.time(); pg.evaluate("async () => { const g = S.layout.groups[1]; S.layout.notDup = [...(S.layout.notDup||[]), [...S.channels.keys()][5]]; await refreshAnalysis(); }"); T["page: duplicate analysis refresh"] = time.time() - t
    t = time.time(); pg.evaluate("render()"); T["page: redraw the board"] = time.time() - t
    pg.evaluate("async () => { await engineOp('reset'); render(); }")   # everything back in Unsorted, so there's lots to re-file
    t = time.time(); pg.evaluate("tool('Re-file every channel').run()"); pg.wait_for_selector("#modalBg.show", timeout=300000); T["page: open Re-file every channel (all channels)"] = time.time() - t
    rows = pg.locator("#modal input[data-i]").count()
    t = time.time(); pg.click("#modal [data-ok]"); pg.wait_for_function("!document.querySelector('#modalBg').classList.contains('show')"); pg.wait_for_timeout(100)
    pg.wait_for_function("(S.layout.members.__unsorted || []).length < 1000", timeout=300000); T[f"page: apply {rows} moves and redraw"] = time.time() - t
    t = time.time(); pg.fill("#search", "golf"); pg.wait_for_timeout(50); T["page: filter as you type"] = time.time() - t
    print("page errors:", errs); b.close()
print(f"\n{n} channels · {len(items)} proposals · rules edit would move {moves} · saved {saved} · update: {upd}")
for k, v in T.items(): print(f"  {v:6.2f}s  {k}")
