# An entry in the collection that isn't on the DVR shows as missing before a save; removed, it stays removed
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1500, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(800)
    slug = pg.evaluate("S.collections[0].slug")
    pg.select_option("#collSel", slug); pg.wait_for_timeout(400)
    if pg.locator("#modalBg.show").count(): pg.click("#modal [data-ok]"); pg.wait_for_timeout(300)
    # someone (or an old save) left an entry in the collection that the DVR no longer has
    pg.evaluate("""async s => { const c = await (await fetch('/dvr/collections/channels/' + s)).json();
      await fetch('/dvr/collections/channels/' + s, { method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ ...c, items: ['gone-forever', ...(c.items || [])] }) }); }""", slug)
    pg.click("#saveBtn"); pg.wait_for_selector("#modalBg.show"); pg.wait_for_timeout(300)
    t1 = pg.inner_text("#modal")
    assert "missing from the DVR" in t1, t1
    assert pg.evaluate("(S.layout.members.__unsorted || []).some(u => u.startsWith('missing|'))"), "shown in Unsorted"
    pg.click("#modal [data-cancel]"); pg.wait_for_timeout(200)
    pg.evaluate("() => { forgetMissing([...S.channels.keys()].filter(u => S.channels.get(u).missing)); persistLayout(); render(); }")
    pg.click("#saveBtn"); pg.wait_for_selector("#modalBg.show"); pg.wait_for_timeout(300)
    t2 = pg.inner_text("#modal")
    assert "missing from the DVR" not in t2, t2
    print("ok"); print("errors:", errs); b.close()
