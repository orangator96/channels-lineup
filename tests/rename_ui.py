# Rename a collection from Managed collections: the DVR's copy gets the new name, the app keeps following it
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1500, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(800)
    slug = pg.evaluate("S.collections[0].slug")
    pg.select_option("#collSel", slug); pg.wait_for_timeout(400)
    if pg.locator("#modalBg.show").count(): pg.click("#modal [data-ok]"); pg.wait_for_timeout(300)
    pg.select_option("#collSel", "__manage"); pg.wait_for_selector("#modalBg.show")
    pg.click(f'#modal [data-rename="{slug}"]'); pg.wait_for_selector("#modal input[type=text]")
    pg.fill("#modal input[type=text]", "Renamed Lineup"); pg.click("#modal [data-ok]")
    pg.wait_for_function("S.collections.some(c => c.name === 'Renamed Lineup')", timeout=5000)
    st = pg.evaluate("({coll: S.layout.collection, name: S.layout.collectionName, shown: document.querySelector('#collSel').selectedOptions[0].textContent})")
    assert st["coll"] == slug and st["name"] == "Renamed Lineup" and st["shown"] == "Renamed Lineup", st
    # a name another collection already has is refused
    other = pg.evaluate("S.collections.find(c => c.slug !== %r)?.name" % slug)
    if other:
        pg.select_option("#collSel", "__manage"); pg.wait_for_selector("#modalBg.show")
        pg.click(f'#modal [data-rename="{slug}"]'); pg.fill("#modal input[type=text]", other); pg.click("#modal [data-ok]"); pg.wait_for_timeout(400)
        assert pg.evaluate("S.collections.find(c => c.slug === %r).name" % slug) == "Renamed Lineup"
    print("rename ok", st); print("errors:", errs)
    b.close()
