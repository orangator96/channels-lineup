# Rules… editor: edit a default rule, add a custom rule, remove a default, restore defaults (mock DVR)
import json
from playwright.sync_api import sync_playwright
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1500)
    pg.click('[data-act="autofile"]'); pg.wait_for_selector('#modalBg.show'); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1200)
    grp = lambda uid: pg.evaluate(f"(() => {{ const g = groupOf({json.dumps(uid)}); return (S.layout.groups.find(x => x.id === g) || {{}}).name || g; }})()")
    qqq, qname = pg.evaluate("(() => { const c = (S.layout.members.__unsorted || []).map(u => S.channels.get(u)).find(c => c && !c.missing && !c.hdhr && /^[a-z0-9 ]+$/i.test(c.name)); return [c.uid, c.name]; })()")
    print(qname, "starts in", grp(qqq))
    def open_rules(name):
        pg.click(f'.col:has(.name:text-is("{name}")) .gedit'); pg.wait_for_selector("#modalBg.show"); pg.wait_for_timeout(500)
    # 1. add a word to Sports' default name rule
    open_rules("Sports")
    inp = pg.locator('.rule:has(b:text-is("Channel name or call sign")) input[data-addterm]').first; inp.fill(qname); inp.press("Enter"); pg.wait_for_timeout(700)
    prev = pg.inner_text("#rPrev"); print("  preview:", prev)
    ok("1 would move" in prev, "preview counts the channel that would move")
    pg.screenshot(path="/tmp/rules_dialog.png")
    pg.click('#modal [data-ok]'); pg.wait_for_selector('#modal h3:has-text("Rules changed")', timeout=10000); pg.wait_for_timeout(300)
    rows = pg.inner_text("#modal .scroll"); print("  proposal:", rows.replace("\n", " | ")[:200])
    pg.click('#modal [data-ok]'); pg.wait_for_timeout(1200)
    ok(grp(qqq) == "Sports", f"{qname} moved to Sports after accepting ({grp(qqq)})")
    tag = pg.evaluate("S.layout.rules.find(r => r.default === 'names:Sports').edited"); ok(tag is True, "edited default rule is marked edited")
    # 2. a custom rule beats the defaults
    wabc = pg.evaluate("[...S.channels.values()].find(c => c.name === 'WABC').uid")
    open_rules("Music"); pg.click("#rAddCustom"); pg.wait_for_timeout(200)
    pg.locator('.rule input[data-cv]').first.fill("WABC"); pg.wait_for_timeout(700); print("  preview:", pg.inner_text("#rPrev"))
    pg.click('#modal [data-ok]'); pg.wait_for_selector('#modal h3:has-text("Rules changed")', timeout=10000); pg.wait_for_timeout(300)
    why = pg.inner_text("#modal .scroll"); print("  proposal:", why.replace("\n", " | ")[:200]); ok("your rule for “Music”" in why, "reason names your rule")
    pg.click('#modal [data-ok]')
    for _ in range(50):
        if grp(wabc) == "Music": break
        pg.wait_for_timeout(100)
    ok(grp(wabc) == "Music", f"WABC moved to Music ({grp(wabc)})")
    # 3. decline: delete News' default name rule; switch the moves off → nothing moves, declines remembered
    before = pg.evaluate("S.layout.members[S.layout.groups.find(g => g.name === 'News').id].length")
    open_rules("News"); pg.locator('.rule:has(b:text-is("Channel name or call sign")) [data-delrule]').click(); pg.wait_for_timeout(700); print("  preview:", pg.inner_text("#rPrev"))
    pg.click('#modal [data-ok]')
    try:
        pg.wait_for_selector('#modal h3:has-text("Rules changed")', timeout=6000); n = pg.locator("#modal input[data-i]").count(); pg.click("#pNone"); pg.click('#modal [data-ok]'); pg.wait_for_timeout(1000)
        after = pg.evaluate("S.layout.members[S.layout.groups.find(g => g.name === 'News').id].length")
        ok(after == before and len(pg.evaluate("Object.keys(S.layout.declined || {})")) >= n, f"switched-off moves stay put ({n} proposed, News {before}→{after}) and are remembered")
    except Exception as e: print("  (no moves proposed)", e)
    # 4. restore defaults
    open_rules("News"); pg.click("#rRestore"); pg.wait_for_timeout(800)
    ok(pg.locator('.rule:has(b:text-is("Channel name or call sign"))').count() == 1, "Restore defaults brings the default rule back")
    pg.click('#modal [data-ok]'); pg.wait_for_timeout(1500)
    if pg.locator('#modal h3:has-text("Rules changed")').count() and pg.is_visible("#modalBg.show"): pg.click('#modal [data-cancel]')
    ok(pg.evaluate("!!S.layout.rules.find(r => r.default === 'names:News' && !r.edited)"), "restored rule is unedited again")
    # 5. ways of matching text and "not": a wildcard finds WABC, "not" turns it round, a broken regex is flagged
    open_rules("Movies"); pg.click("#rAddCustom"); pg.wait_for_timeout(200)
    pg.select_option('.rule select[data-chow]', "wildcard"); pg.wait_for_timeout(200)
    pg.locator('.rule input[data-cv]').first.fill("wab?"); pg.wait_for_timeout(700)
    prev = pg.inner_text("#rPrev"); print("  wildcard preview:", prev)
    ok("WABC" in prev or "1 would move" in prev, "wildcard wab? finds WABC")
    pg.locator('.rule input[data-cnot]').first.check(); pg.wait_for_timeout(700)
    ok(pg.locator('.rule select[data-chow] option:checked').inner_text() == "doesn't match", "not turns the wording round")
    pg.screenshot(path="/tmp/rules_not.png")
    pg.select_option('.rule select[data-chow]', "regex"); pg.wait_for_timeout(200)
    pg.locator('.rule input[data-cv]').first.fill("(["); pg.locator('.rule input[data-cv]').first.press("Tab"); pg.wait_for_timeout(400)
    ok(pg.locator('.cond:has-text("not a valid regex")').count() == 1, "a broken regex is flagged")
    pg.click('#modal [data-cancel]'); pg.wait_for_timeout(300)
    print("errors:", errs); b.close()
