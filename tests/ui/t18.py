# Stacked duplicates (the DVR's stack setting): antenna copies, guide and number modes (mock DVR)
from playwright.sync_api import sync_playwright
def rows(pg,n): return [" ".join(x.split()) for x in pg.locator(f'.col:has(.name:text-is("{n}")) .ch').all_inner_texts()]
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1500,"height":900}); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1000)
    print("mode:", pg.evaluate("stackMode()"), "| found:", pg.evaluate("S.stackFound"))
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show')
    prop=[" ".join(x.split()) for x in pg.locator("#modal .srcrow").all_inner_texts()]
    print("proposals mention DUO copies:", [x for x in prop if "DUO" in x])
    pg.click('#modal [data-ok]'); pg.wait_for_timeout(300)
    print("Local Stations:", rows(pg,"Local Stations")[:6])
    print("WCBS dup?:", pg.evaluate("() => [...S.channels.values()].filter(c=>c.name==='WCBS').map(c=>[c.source,c.dup,c.stackN,!!c.stackOf])"))
    print("CBS HD (TVE) / CBS 2.2 dup in number mode:", pg.evaluate("() => [...S.channels.values()].filter(c=>c.raw.Station==='11111').map(c=>[c.name,c.dup,c.stackN])"))
    # move the stack: the follower travels with it
    pg.click('.col:has(.name:text-is("Local Stations")) .ch:has(.nm:text-is("WNBC")) >> nth=0'); pg.select_option("#moveTo", label="News"); pg.click("#moveBtn"); pg.wait_for_timeout(150)
    print("News after moving WNBC:", rows(pg,"News"))
    # switch to guide mode: same-station TVE/antenna CBS now stacked, not dup
    pg.click("#settingsBtn"); pg.select_option("#stackMode","guide"); pg.click("#closeSettings"); pg.wait_for_timeout(200)
    print("guide mode CBS:", pg.evaluate("() => [...S.channels.values()].filter(c=>c.raw.Station==='11111').map(c=>[c.name,c.dup,c.stackN])"))
    print("review chip:", pg.inner_text("#statusPick"))
    print("errors:", errs); b.close()
