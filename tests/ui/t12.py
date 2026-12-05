# Duplicate sets found by Gracenote ID and name (mock DVR)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1600,"height":900})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(900)
    sets=pg.evaluate("""() => { markDuplicates(); const seen=new Set(), out=[];
      for (const l of S.dupSetOf.values()) { if (seen.has(l)) continue; seen.add(l); out.push(l.map(c=>`${c.name}@${c.source}#${c.raw.Station||'-'}`)); } return out; }""")
    for x in sets: print("dup set:", x)
    print("errors:", errs); b.close()
