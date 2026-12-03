# The Python engine (channels_lineup.py) running tests/parity/ops.json against a DVR → JSON results on stdout.
# usage: python3 run_py.py DVR_URL [layout.json]
import importlib.util, json, os, sys, copy
os.environ.setdefault("DATA_DIR", "/tmp/parity_py")
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("cl", os.path.join(here, "..", "..", "channels_lineup.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
n = [0]
def nid():
    n[0] += 1; return "g%07d" % n[0]
m._new_id = nid
m.log = lambda msg: None
dvr = sys.argv[1]
L = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
ops = json.load(open(os.path.join(here, "ops.json")))
snap = m.Snapshot(dvr); snap.load(L)
out, last_items, last_open = [], [], {}

def groups_of(L): return [m.UNSORTED] + [g["id"] for g in L["groups"]]
def page(lu, extra): return dict(lu.page_json(), **extra)
for o in ops:
    op, body = o["op"], dict(o.get("body") or {})
    if op == "snapshot":
        out.append({"op": op, "r": snap.to_json()}); continue
    if op == "guide":
        info = snap.load_guide(); lu = m.Lineup(snap, copy.deepcopy(L))
        out.append({"op": op, "r": {"guide": info, "guesses": lu.guesses_json(), "guessesAsIs": lu.guesses_json(True), "guideTypes": lu.guide_json(), "derived": snap.derived_json()}}); continue
    if op == "analyze":
        out.append({"op": op, "r": m.analyze_dups(snap.ch, snap.prio, L, (snap.stack_found or {}).get("value"))}); continue
    if op == "forget-known":
        drop = L["known"][-o["n"]:]
        L["known"] = L["known"][:-o["n"]]
        for l in L["members"].values():
            for u in drop:
                if u in l: l.remove(u)
        out.append({"op": op, "r": drop}); continue
    if o.get("uidsFrom"):
        body["uids"] = [u for g in groups_of(L) for u in L["members"].get(g, [])] if o["uidsFrom"] == "all" else list(L["members"].get(o["uidsFrom"]) or [])
    if op == "apply-all":
        op, body = "apply", {"ticked": last_items, "unticked": []}
    if op == "sort":
        body = {"gids": groups_of(L), "by": o["by"]}
    if op == "file-new":
        body = {"uids": last_open.get("arrived") or []}
    if op == "keep-second":
        a = m.analyze_dups(snap.ch, snap.prio, L, (snap.stack_found or {}).get("value"))
        op, body = "keep", {"uid": a["sets"][0]["uids"][-1] if a["sets"] else None}
    if op in ("rules", "rules-preview", "rule-defaults"):
        gid = L["groups"][1]["id"]
        rules = [r for r in L["rules"] if r["group"] == gid]
        if o.get("custom"):
            rules = rules + [{"kind": "custom", "when": "any", "conds": [{"field": "name", "value": "a"}, {"field": "number", "value": "1", "value2": "20"}]},
                             {"kind": "names", "mode": "word", "terms": ["fox", "/w[a-z]+/"]}]
        body = {"gid": gid, "rules": rules, "settings": {"antennaGroup": None}}
    lu, extra, write = m.Lineup(snap, copy.deepcopy(L)), {}, True
    if op == "reset":
        old = lu.L
        lu = m.Lineup(snap, dict(m.new_layout(), **{k: old[k] for k in ("collection", "collectionName", "known", "knownInfo", "rev") if k in old}))
    if op in ("open", "reset"):
        lu.open()
        extra = {"arrived": lu.just_arrived, "removed": lu.removed, "removedNames": lu.removed_names, "offlineKept": lu.offline_kept, "deleted": lu.notices.get("deleted") or []}
        last_open = extra
    else:
        lu.attach(); lu.match_collection()
    if op == "file-new": extra = {"placed": lu.file_new(body.get("uids") or [])}
    elif op == "propose":
        extra, write = {"items": lu.propose_dups() if body.get("dups") else lu.propose(body.get("uids") or [], bool(body.get("asIs")))}, False
        last_items = extra["items"]
    elif op == "apply": extra = {"moved": lu.apply(body.get("ticked") or [], body.get("unticked") or [])}
    elif op == "keep": extra = {"moved": lu.keep_copy(body.get("uid"))}
    elif op == "file-selected":
        moved, none = lu.file_selected(body.get("uids") or []); extra = {"moved": moved, "none": none}
    elif op == "sort":
        for gid in body["gids"]: lu.sort_list(gid, body["by"])
    elif op in ("rules", "rules-preview"):
        old = lu.rules; lu.set_group_rules(body["gid"], body["rules"], body["settings"])
        items = lu.rule_moves(old); matches = lu.rule_matches(body["gid"])
        extra = {"items": items, "matches": len(matches), "sample": matches[:8]}; write = op == "rules"
    elif op == "rule-defaults": extra, write = {"rules": m.default_rules_for(body["gid"], lu.L)}, False
    elif op == "plan":
        plan, sections = lu.plan(); extra, write = {"plan": plan, "sections": sections}, False
    r = page(lu, extra)
    out.append({"op": o["op"], "r": json.loads(json.dumps(r))})
    if write: L = lu.L
print(json.dumps(out))
