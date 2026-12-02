# Python guess_type vs the page's guessType, for every channel on the mock DVR
import importlib.util, json, os, sys
from playwright.sync_api import sync_playwright
ref = len(sys.argv) > 1
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch")
    if ref:
        pg.evaluate("async () => { S.layout.refM3U = 'http://127.0.0.1:18089/ref.m3u'; await loadRefM3U(S.layout.refM3U, true); }")
    js = pg.evaluate("async () => { await guidePromise; const o = {}; for (const c of S.channels.values()) if (!c.missing) o[c.uid] = [guessType(c), c.why]; return o; }")
    pg.wait_for_timeout(800); b.close()
spec = importlib.util.spec_from_file_location("cl", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "channels_lineup.py")); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
u = m.Updater("http://127.0.0.1:18089"); u.L = json.load(open("/tmp/ld/channels_layout.json"))
if ref: u.L["refM3U"] = "http://127.0.0.1:18089/ref.m3u"
u.load_channels(); u.load_categories(list(u.ch))
py = {k: list(m.guess_type(c) or (None, "no rule matched")) for k, c in u.ch.items()}
diff = [(k, js.get(k), py.get(k)) for k in set(js) | set(py) if (js.get(k) or [None])[0] != (py.get(k) or [None])[0] or (js.get(k) or [0, 0])[1] != (py.get(k) or [0, 0])[1]]
print(f"channels {len(js)} js / {len(py)} py; differences: {len(diff)}"); [print("  ", d) for d in diff[:15]]
print("errors:", errs)
