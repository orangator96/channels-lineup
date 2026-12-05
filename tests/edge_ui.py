# Odd and hostile channel data reaches the page: names, call signs, IDs and logos with markup, quotes, unicode and
# control characters (mock DVR). Nothing may run, everything shows as plain text, every channel is on the board.
import json
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
PWN = "window.__pwned=(window.__pwned||0)+1"
odd = [
    {"ID": "e|1", "GuideNumber": "901", "GuideName": f'<img src=x onerror="{PWN}">', "CallSign": "XSS1"},
    {"ID": "e2", "GuideNumber": "902", "GuideName": f'"><svg onload="{PWN}">', "CallSign": f"'><b onmouseover={PWN}>"},
    {"ID": "e 3/&", "GuideNumber": "903", "GuideName": "Café Ñoño 📺 «quoted» & <tags>"},
    {"ID": "e4", "GuideNumber": "904", "GuideName": "Logo Breaker", "Logo": f'x" onerror="{PWN}'},
    {"ID": "e5", "GuideNumber": "905", "GuideName": "JS Logo", "Logo": f"javascript:{PWN}"},
    {"ID": "e6", "GuideNumber": "906", "GuideName": "Tab\there\nnewline"},
    {"ID": "e7", "GuideNumber": "907", "GuideName": "L" * 200},
    {"ID": "e8", "GuideNumber": "908", "GuideName": "1234"},
    {"ID": "__proto__", "GuideNumber": "909", "GuideName": "Proto Channel"},
    {"ID": "e10", "GuideNumber": "910", "GuideName": "${alert(1)} {{7*7}} %s %n", "Categories": [f'<i onmouseover="{PWN}">cat</i>']},
]
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; dialogs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    json.dump({"add": odd, "remove": []}, open("/tmp/extra.json", "w"))
    json.dump([f'<img src=x onerror="{PWN}"> Game', "Game & \"Quotes\"", "Bad|Pipe Game"], open("/tmp/events.json", "w"))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(2500)
    names = pg.locator(".ch .nm").all_inner_texts()
    for c in odd:
        shown = " ".join(c["GuideName"].split())
        ok(any(" ".join(n.split()).startswith(shown[:60]) for n in names), f"on the board as text: {shown[:40]!r}")
    ok(any("Bad|Pipe Game" in n for n in names), "event channel with | in its ID is on the board")
    # hover every odd channel's card, then search, select, menu, and the source filter
    for c in odd[:6] + odd[9:]:
        loc = pg.locator(".ch").filter(has_text=c["GuideName"][:12]).first
        if loc.count():
            loc.scroll_into_view_if_needed(); loc.hover(); pg.wait_for_timeout(700)
    card = pg.inner_text("#hovercard") if pg.locator("#hovercard").count() else ""
    pg.fill("#search", "<img"); pg.wait_for_timeout(500)
    ok(pg.locator(".ch:visible").count() >= 1, "search finds a name with markup in it")
    pg.fill("#search", ""); pg.wait_for_timeout(300)
    loc = pg.locator(".ch").filter(has_text="Café").first; loc.click(button="right"); pg.wait_for_timeout(300)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    pg.click('[data-act="autofile"]'); pg.wait_for_timeout(800)
    review = pg.inner_text("#modal") if pg.is_visible("#modalBg.show") else ""
    if pg.is_visible("#modalBg.show"): pg.click("#modal [data-cancel]") if pg.locator("#modal [data-cancel]").count() else pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    # a group named with markup, then save to the DVR and reload: the odd IDs go out as they are and come back placed
    pg.click("#addGroupBtn"); pg.fill("#gName", f'<img src=x onerror="{PWN}"> Group'); pg.click("[data-ok]"); pg.wait_for_timeout(300)
    ok(any("<img" in n for n in pg.locator(".col-head .name").all_inner_texts()), "group name shows as text")
    pg.select_option("#collSel", "all"); pg.wait_for_timeout(700)
    pg.click("#saveBtn"); pg.wait_for_timeout(300)
    if pg.locator("[data-ok]").count(): pg.click("[data-ok]")
    pg.wait_for_timeout(800)
    items = json.load(open("/tmp/last_put.json"))["items"] if __import__("os").path.exists("/tmp/last_put.json") else []
    ok(all(k in items for k in ("e|1", "e 3/&", "__proto__", "e10")), f"saved collection has the odd IDs as they are ({len(items)} items)")
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(2000)
    names = pg.locator(".ch .nm").all_inner_texts()
    ok(sum(1 for c in odd if any(" ".join(n.split()).startswith(" ".join(c["GuideName"].split())[:60]) for n in names)) == len(odd), "all still on the board after a reload")
    ok(pg.evaluate("window.__pwned || 0") == 0, "no injected script ran")
    ok(not dialogs, f"no alert or prompt appeared {dialogs}")
    ok(pg.evaluate("document.querySelectorAll('svg[onload], b[onmouseover], i[onmouseover]').length") == 0, "no injected elements in the page")
    ok(pg.evaluate("[...document.querySelectorAll('img')].every(i => !/^javascript:/i.test(i.getAttribute('src') || ''))"), "no javascript: image sources")
    print("errors:", errs); b.close()
