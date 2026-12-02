# Compare what the page shows now with a capture from the old all-in-the-page version (ref file argument).
import json, sys
from playwright.sync_api import sync_playwright
ref = json.load(open(sys.argv[1]))
NAMES = {"Locals": "Local Stations"}  # a guess used to be a category; now it's the group the rules point to
for v in ref["ch"].values():
    for k in ("g", "a"):
        if v.get(k): v[k] = NAMES.get(v[k], v[k])
    if v.get("gt"): v["gt"] = {"type": NAMES.get(v["gt"]["type"], v["gt"]["type"]), "share": v["gt"]["share"]}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:18090/"); pg.wait_for_selector(".ch")
    r = pg.evaluate("""async () => { await guidePromise; await new Promise(r=>setTimeout(r,500)); if (typeof markDuplicates === 'function') markDuplicates(); const o = {};
      for (const c of S.channels.values()) if (!c.missing) o[c.uid] = {g: guessType(c), why: c.why, a: guessType(c, true), m3u: c.m3uGroup, gen: c.m3uGenres, desc: c.m3uDesc||"", tvg: c.tvgId||"", gt: c.guideType, gs: c.guideSummary||"", stack: c.stackOf||null, dup: (S.dupSetOf.get(c.uid)||[]).map(x=>x.uid)};
      return {ch: o, layout: S.layout}; }""")
    b.close()
for v in r["ch"].values():
    for k in ("g", "a"):
        if v.get(k): v[k] = v[k].removesuffix(" (new group)")
bad = 0
for u in sorted(set(ref["ch"]) | set(r["ch"])):
    a, n = ref["ch"].get(u), r["ch"].get(u)
    if a != n:
        bad += 1
        if a and n and set(k for k in a if a[k] != n[k]) == {"gs"} and sorted(a["gs"].split(", ")) == sorted(n["gs"].split(", ")):
            bad -= 1; continue  # tied guide percentages: order isn't meaningful
        if bad <= 8: print("DIFF", u, {k: (a.get(k) if a else None, n.get(k) if n else None) for k in (a or n) if not a or not n or a.get(k) != n.get(k)})
def lk(L):
    nm = {g["id"]: g["name"] for g in L["groups"]}
    out = {k: v for k, v in L.items() if k not in ("rev", "unsaved", "tipSeen", "typeGroups", "members", "groups", "rules", "antennaGroup", "knownInfo")}
    out["groups"] = [g["name"] for g in L["groups"]]
    out["members"] = {nm.get(k, k): v for k, v in L["members"].items() if v}
    out["typeGroups"] = {t: nm.get(g, g) for t, g in (L.get("typeGroups") or {}).items()}
    return out
la, lb = lk(ref["layout"]), lk(r["layout"])
ld = [k for k in set(la) | set(lb) if la.get(k) != lb.get(k)]
for k in ld[:3]: print("  layout", k, "\n   ref", str(la.get(k))[:300], "\n   now", str(lb.get(k))[:300])
print(f"{len(r['ch'])} channels, {bad} differ; layout keys differing: {ld}; page errors: {errs}")
