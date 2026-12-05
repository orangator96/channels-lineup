# The chosen collection is followed when the DVR renames it (same or new slug) (mock DVR)
import urllib.request
from playwright.sync_api import sync_playwright
def sel(pg): return pg.eval_on_selector("#collSel","s=>s.options[s.selectedIndex].text")
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page()
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(700)
    print("initial:", sel(pg))
    urllib.request.urlopen("http://127.0.0.1:18089/mock/rename-keep-slug")
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(700); print("renamed, same slug:", sel(pg))
    urllib.request.urlopen("http://127.0.0.1:18089/mock/rename")
    pg.reload(); pg.wait_for_selector(".ch"); pg.wait_for_timeout(300); print("renamed, new slug:", sel(pg), "| save disabled:", pg.is_disabled("#saveBtn"), "| toast:", pg.inner_text("#toast"))
    print("errors:", errs); b.close()
