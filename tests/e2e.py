# End to end with the server: updates, new and removed channels, saving, the layout file (mock DVR)
import json, os, time, urllib.request, shutil
from playwright.sync_api import sync_playwright
B = "http://localhost:18090"; D = "http://127.0.0.1:18089"; LF = "/tmp/ld/channels_layout.json"
def req(m, u, body=None):
    r = urllib.request.Request(u, data=None if body is None else json.dumps(body).encode(), method=m, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=200) as f: return json.loads(f.read() or "null")
puts = lambda: sum(1 for _ in open("/tmp/puts.jsonl")) if os.path.exists("/tmp/puts.jsonl") else 0
lay = lambda: json.load(open(LF))
def where(L, name_part):
    names = {g["id"]: g["name"] for g in L["groups"]} | {"__unsorted": "Unsorted", "__excluded": "Excluded"}
    out = {}
    for gid, l in L["members"].items():
        for u in l:
            nm = L["knownInfo"].get(u, {}).get("name", u)
            if name_part.lower() in nm.lower(): out[nm + " @" + u.split("|")[0]] = names.get(gid, gid)
    return out
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 850}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B); pg.wait_for_selector(".ch"); pg.select_option("#collSel", "all"); pg.wait_for_timeout(600)  # first run: choose where to save
    # dynamic event source in its own collection, then a first save from the app
    pg.evaluate("""async () => { await guidePromise; S.layout.dynamicSources = {"M3U-Events": {sort: "name"}}; await reapplyLayout();
        const g = S.layout.groups.find(g => g.id === S.layout.dynamicSources["M3U-Events"].group); g.saveTo = "own"; S.dirty = true;
        await saveToDVR(); await flushLayout(); }""")
    pg.wait_for_timeout(500)
    ok(lay().get("unsaved") is False and "rev" in lay(), f"page persisted unsaved=false and rev ({lay().get('rev')})")
    n0 = puts(); r = req("POST", B + "/local/update")
    ok(r["status"] == "ok" and r["summary"] == "No changes" and puts() == n0, f"no-op update writes nothing: {r['summary']}, puts {puts()-n0}")
    # new channels on TVE, one removed, an event ends and another starts
    json.dump({"add": [{"ID": "9001", "GuideNumber": "901", "GuideName": "CNN International", "CallSign": "CNNI"},
                       {"ID": "9002", "GuideNumber": "902", "GuideName": "NFL Network", "CallSign": "NFLNET"},
                       {"ID": "9003", "GuideNumber": "903", "GuideName": "Zzyzx Unknown", "CallSign": ""},
                       {"ID": "9010", "GuideNumber": "910", "GuideName": "FOX 45 Baltimore", "CallSign": "WBFF", "Station": "44445"}], "remove": []}, open("/tmp/extra.json", "w"))
    json.dump(["Game A", "Game C", "Game D"], open("/tmp/events.json", "w"))
    shutil.copy(LF, "/tmp/pre.json")
    r = req("POST", B + "/local/update"); L = lay()
    print("  summary:", r["summary"]); [print("  new:", x["name"], "→", x["group"], "|", x["why"]) for x in r["new"]]
    ok(any(x["name"] == "CNN International" and x["group"] == "News" for x in r["new"]) and any(x["name"] == "NFL Network" and x["group"] == "Sports" for x in r["new"]), "new channels filed by rules")
    ok(any(x["name"] == "FOX 45 Baltimore" and x["group"] == "Excluded" for x in r["new"]), "new lower-priority duplicate goes to Excluded")
    ok([x["name"] for x in r["gone"]] == ["Game B"], f"ended event dropped: {[x['name'] for x in r['gone']]}")
    ok(len(r["saved"]) == 2, f"saved main + events collections: {r['saved']}")
    ok(all(any(L['knownInfo'][u]['name'] == n for u in L["pendingNew"]) for n in ("CNN International", "NFL Network")), "new channels flagged for review")
    last = json.loads(open("/tmp/last_put.json").read()) if os.path.exists("/tmp/last_put.json") else {}
    allc = [c for c in req("GET", D + "/dvr/collections/channels")]
    main = next(c for c in allc if c["slug"] == L["collection"]); ev = next(c for c in allc if c["slug"] != L["collection"] and c["items"] and "Game" in json.dumps(L["knownInfo"]) and c["slug"] == next(g for g in L["groups"] if g.get("saveTo") == "own")["collSlug"])
    ok("9001" in main["items"] and "9002" in main["items"], "new channels are in the main collection")
    evnames = [L["knownInfo"].get(f"M3U-Events|{k}", {}).get("name", k) for k in ev["items"]]
    ok(evnames == ["Game A", "Game C", "Game D"], f"events collection sorted by name: {evnames}")
    # parity: the page, given the same starting layout, files the same channels the same way
    job = L; shutil.copy("/tmp/pre.json", LF)
    pg.goto(B); pg.wait_for_selector(".ch"); pg.evaluate("async () => { await guidePromise; await new Promise(r => setTimeout(r, 300)); await flushLayout(); }"); pg.wait_for_timeout(600)
    page = lay(); ign = lambda L: {k: v for k, v in L["members"].items()}
    gname = lambda L: {g["id"]: g["name"] for g in L["groups"]}
    norm = lambda L: {gname(L).get(k, k): v for k, v in L["members"].items() if v}
    a, bb = norm(job), norm(page)
    diffs = {k: (a.get(k), bb.get(k)) for k in set(a) | set(bb) if a.get(k) != bb.get(k)}
    ok(not diffs, f"job layout == page layout for the same arrivals ({len(diffs)} groups differ)")
    for k, v in list(diffs.items())[:4]: print("   ", k, "\n      job ", v[0], "\n      page", v[1])
    # restore the job's layout for the safety checks
    json.dump(job, open(LF, "w"))
    # edited in Channels → not overwritten
    req("PUT", D + f"/dvr/collections/channels/{job['collection']}", dict(main, items=main["items"][::-1]))
    json.dump({"add": [{"ID": "9004", "GuideNumber": "904", "GuideName": "Bloomberg TV", "CallSign": "BLOOM"}], "remove": []}, open("/tmp/extra.json", "w"))
    n0 = puts(); r = req("POST", B + "/local/update")
    ok(puts() == n0 and any("changed in Channels" in s for s in r["skipped"]), f"edited collection not overwritten: {r['skipped']}")
    req("PUT", D + f"/dvr/collections/channels/{job['collection']}", main)  # put it back
    # source fails → whole run skipped
    open("/tmp/fail_TVE-Comcast", "w").write("x"); r = req("POST", B + "/local/update"); os.remove("/tmp/fail_TVE-Comcast")
    ok(r["status"] == "skipped" and "Couldn't load" in r["summary"], f"offline source skips: {r['summary']}")
    # saving after updates switched off → filed on the board, DVR untouched
    pg.goto(B); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1500)
    pg.evaluate("async () => { S.layout.autoSave = false; await writeLayout(); }")
    json.dump({"add": [{"ID": "9006", "GuideNumber": "906", "GuideName": "France 24", "CallSign": "F24"}], "remove": []}, open("/tmp/extra.json", "w"))
    n0 = puts(); r = req("POST", B + "/local/update")
    ok(puts() == n0 and any("saving after updates is off" in s for s in r["skipped"]) and any(x["name"] == "France 24" for x in r["new"]), f"autoSave off: filed but not saved ({r['summary']})")
    pg.goto(B); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1500)
    pg.evaluate("async () => { S.layout.autoSave = true; await writeLayout(); }")
    # unsaved changes in the page → layout updated, DVR untouched
    pg.goto(B); pg.wait_for_selector(".ch"); pg.wait_for_timeout(1500)
    pg.evaluate("async () => { const g = S.layout.groups[1]; moveUids([S.layout.members[g.id][0]], '__unsorted'); touch(); await flushLayout(); }")
    json.dump({"add": [{"ID": "9005", "GuideNumber": "905", "GuideName": "NHK World", "CallSign": "NHK"}], "remove": []}, open("/tmp/extra.json", "w"))
    rev0 = pg.evaluate("S.layout.rev")
    n0 = puts(); r = req("POST", B + "/local/update")
    ok(puts() == n0 and any("unsaved" in s for s in r["skipped"]) and any(x["name"] == "NHK World" for x in r["new"]), f"unsaved edits: filed but not saved ({r['summary']})")
    # the page notices the background change and reloads; stale write is refused
    pg.wait_for_timeout(500)
    st = pg.evaluate("async () => { const before = " + str(rev0) + "; await refreshUpdate(true); await new Promise(r => setTimeout(r, 2500)); return [before, S.layout.rev, S.dirty, !!document.querySelector('.ch .nm') && [...document.querySelectorAll('.nm')].some(e => e.textContent === 'NHK World')]; }")
    ok(st[1] > st[0] and st[2] is True and st[3], f"page reloaded after background update (rev {st[0]}→{st[1]}, still unsaved={st[2]}, NHK shown={st[3]})")
    code = None
    try: req("PUT", B + "/local/layout", dict(lay(), rev=1))
    except urllib.error.HTTPError as e: code = e.code
    ok(code == 409, f"stale layout write refused ({code})")
    # Update Now button + settings
    pg.click("#updateBtn"); pg.wait_for_function("() => !document.querySelector('#updateBtn').classList.contains('busy')", timeout=60000)
    print("  header:", pg.inner_text("#updStatus"))
    pg.click("#settingsBtn"); pg.select_option("#updEvery", "360"); pg.wait_for_timeout(500)
    ok(req("GET", B + "/local/update")["every"] == 360, "schedule changed in the app")
    print("  info:", pg.inner_text("#updInfo")[:120])
    
    pg.select_option("#updEvery", ""); pg.wait_for_timeout(300)
    ok(req("GET", B + "/local/update")["everyFrom"] == "default", "back to default")
    pg.click("#closeSettings"); pg.wait_for_timeout(300)
    print("errors:", errs); b.close()
