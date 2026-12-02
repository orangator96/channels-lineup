# ---------------------------------------------------------------- Background update
# A Python port of what the page does on load when channels have appeared or gone:
#   reconcile() → enforceDynamic() → placeNewArrivals() → fileLowerCopies() → save.
# The rule tables are read out of the page's own code (PAGE), so both always use the same rules.
# Missing (removed) channels are left for the page to show; nothing is ever dropped from a collection
# except ended channels of dynamic (event) sources, exactly as the page does.

UNSORTED, EXCLUDED = "__unsorted", "__excluded"
TYPE_DEFAULT_NAMES = {"Locals": "Local Stations"}
STATE_FILE = os.path.join(DATA_DIR, "lineup_state.json")
_layout_lock = threading.RLock()     # guards channels_layout.json (page PUTs and the updater)
_run_lock = threading.Lock()         # one update at a time


def _js_table(name):
    """Read `const NAME = [["Label", /regex/flags], ...];` from the page's script."""
    m = re.search(r"const %s = \[(.*?)\n?\];" % name, PAGE, re.S)
    if not m:
        raise RuntimeError(f"rule table {name} not found in page")
    out = []
    for label, pat, flags in re.findall(r'\[\s*"([^"]+)",\s*/((?:\\.|[^/\\\n])+)/([a-z]*)\s*\]', m.group(1)):
        out.append((label, re.compile(pat, re.I if "i" in flags else 0)))
    return out


def _js_regex(name):
    m = re.search(r"const %s = /((?:\\.|[^/\\\n])+)/([a-z]*);" % name, PAGE)
    if not m:
        raise RuntimeError(f"regex {name} not found in page")
    return re.compile(m.group(1), re.I if "i" in m.group(2) else 0)


TYPE_RULES, GENRE_RULES, GUIDE_RULES = _js_table("TYPE_RULES"), _js_table("GENRE_RULES"), _js_table("GUIDE_RULES")
GUIDE_SKIP, NETWORK_RE = _js_regex("GUIDE_SKIP"), _js_regex("NETWORK_RE")
PALETTE = json.loads(re.search(r"const PALETTE = (\[.*?\]);", PAGE).group(1))


def _jstr(v):
    """String(v) as JavaScript would write it."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


_NUM_RE = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")


def num_val(n):
    m = _NUM_RE.match(_jstr(n))
    return float(m.group(1)) if m else 1e9


def _nat(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", (s or "").casefold())]


def is_hdhr(dev):
    did, prov = str(dev.get("DeviceID") or ""), str(dev.get("Provider") or "").lower()
    if re.match(r"^[a-z]+-", did, re.I):
        return False
    if prov and not re.search(r"hdhr|hdhomerun|silicondust", prov):
        return False
    return bool(re.match(r"^[0-9a-f]{8}$", did, re.I) or re.search(r"hdhr|hdhomerun|silicondust", prov))


def is_m3u(dev):
    return bool(re.match(r"^m3u-", dev.get("DeviceID") or "", re.I) or re.search(r"m3u", dev.get("Provider") or "", re.I))


def _first(*vals):
    for v in vals:
        if v:
            return v
    return vals[-1] if vals else None


def norm_name(n):
    n = re.sub(r"\((east|west|pacific|hd)\)|\b(hd|hdtv|east|west)\b", "", str(n or "").lower())
    return re.sub(r"[^a-z0-9]+", "", n)


def map_label(text):
    if not text:
        return None
    for part in [x.strip() for x in re.split(r"[;|,/]", str(text)) if x.strip()]:
        for t, rx in GENRE_RULES:
            if rx.search(part):
                return t
    return None


def first_group(g):
    return str(g or "").split(";")[0].strip()


def type_from_guide(g):
    if not g or not g.get("total"):
        return None
    total = g["total"]
    es = (g.get("langs") or {}).get("es", 0)
    if es / total >= 0.5:
        return {"type": "Spanish", "share": es / total}
    score = {}
    for cat, sec in (g.get("cats") or {}).items():
        t = None
        if re.match(r"^sports (non-)?event$", cat, re.I):
            t = "Sports"
        elif not GUIDE_SKIP.search(cat):
            for typ, rx in GUIDE_RULES:
                if rx.search(cat):
                    t = typ
                    break
        if t:
            score[t] = max(score.get(t, 0), 0) + sec
    for t in ("Movies", "Sports"):
        if score.get(t, 0) / total >= 0.5:
            return {"type": t, "share": score[t] / total}
    order = [r[0] for r in GUIDE_RULES]
    if not score:
        return None
    best = sorted(score.items(), key=lambda kv: (-kv[1], order.index(kv[0]) if kv[0] in order else -1))[0]
    share = min(1, best[1] / total)
    return {"type": best[0], "share": share} if share >= 0.35 else None


def guess_type(c):
    """Port of guessType2 (asIs = false). Returns (type, why) or None."""
    if c["hdhr"]:
        aff = str(_first(c["raw"].get("Affiliate"), c["raw"].get("affiliate"), c["raw"].get("AffiliateName"), "") or "").strip()
        if aff and NETWORK_RE.search(aff):
            return "Locals", f"antenna: {aff} affiliate"

        def name_rule(hay):
            for t, rx in TYPE_RULES:
                if t == "Entertainment":
                    continue
                m = rx.search(hay)
                if m:
                    return t, m.group(0)
            return None
        by_aff = aff and name_rule(aff)
        if by_aff:
            return by_aff[0], f"antenna: {aff} network"
        by_name = name_rule(f"{c['name']} {c['callsign']}")
        if by_name:
            return by_name[0], f"antenna, name matches “{by_name[1]}”"
        net = NETWORK_RE.search(f"{c['name']} {c['callsign']}")
        if net:
            return "Locals", f"antenna: {net.group(1).upper()} station"
        gt = c.get("guideType")
        if gt and gt["share"] >= 0.55:
            return gt["type"], f"antenna, guide data: {round(100 * gt['share'])}% of the next 24h"
        return "Locals", "antenna channel, no network or content match"
    if c["m3uGroup"] or c["m3uGenres"]:
        m = map_label(c["m3uGroup"]) or map_label(c["m3uGenres"])
        if m:
            return m, (f"M3U group “{c['m3uGroup']}”" if c["m3uGroup"] else f"M3U genres “{c['m3uGenres']}”")
        if c["m3uGroup"] and not re.match(r"^(undefined|none|other|misc|all|channels?)$", first_group(c["m3uGroup"]), re.I):
            return first_group(c["m3uGroup"]), f"M3U group “{c['m3uGroup']}”"
    gt = c.get("guideType")
    if gt:
        return gt["type"], f"guide data: {round(100 * gt['share'])}% of the next 24h"
    cats = " ".join(_jstr(x) for x in c["categories"]).lower()
    w = "channel categories from the DVR"
    for rx, t in ((r"news", "News"), (r"sport", "Sports"), (r"movie|film", "Movies"),
                  (r"kid|child|family|animation", "Kids & Family"), (r"music", "Music")):
        if re.search(rx, cats):
            return t, w
    hay = f"{c['name']} {c['callsign']}"
    for t, rx in TYPE_RULES:
        m = rx.search(hay)
        if m:
            return t, f"name matches “{m.group(0)}”"
    return None


def _new_id():
    import random
    return "g" + "".join(random.choice("0123456789abcdefghijklmnopqrstuvwxyz") for _ in range(7))


def read_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def write_state(st):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE_FILE)


def read_layout():
    try:
        with open(LAYOUT_FILE) as f:
            return json.load(f)
    except Exception:
        return None


def write_layout(lay):
    """Write the layout, bumping its revision. Caller holds _layout_lock."""
    cur = read_layout() or {}
    lay["rev"] = int(cur.get("rev") or 0) + 1
    tmp = LAYOUT_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(lay, f)
    os.replace(tmp, LAYOUT_FILE)
    return lay["rev"]


class Updater:
    """One update run against the DVR. Mirrors the page's data model (see DESIGN.md)."""

    def __init__(self, dvr):
        self.dvr = dvr
        self.log = {"new": [], "gone": [], "saved": [], "skipped": [], "notes": []}

    # --- DVR I/O
    def get(self, path, timeout=30):
        return json.loads(_http_get(self.dvr + path, timeout) or "null")

    def put(self, path, obj):
        req = urllib.request.Request(self.dvr + path, data=json.dumps(obj).encode(), method="PUT",
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
        with _urlopen(req, 30) as r:
            return r.read()

    # --- helpers over the layout
    def members(self, gid):
        return self.L["members"].setdefault(gid, [])

    def group_of(self, uid):
        for g, l in self.L["members"].items():
            if uid in l:
                return g
        return UNSORTED

    def dyn_cfg(self, dev):
        return (self.L.get("dynamicSources") or {}).get(dev)

    def src_off(self, c):
        return c["deviceId"] in (self.L.get("excludedSources") or [])

    def number_of(self, uid):
        c = self.ch.get(uid)
        if c:
            return c["number"]
        return (self.L.get("knownInfo") or {}).get(uid, {}).get("number", "")

    def key_of(self, uid):
        c = self.ch.get(uid)
        if c:
            return c["key"], c["altKeys"]
        k = (self.L.get("knownInfo") or {}).get(uid, {}).get("key")
        return _jstr(k if k is not None else uid[uid.index("|") + 1:]), []

    def ensure_group(self, typ):
        L = self.L
        tg = L.setdefault("typeGroups", {})
        g = next((g for g in L["groups"] if tg.get(typ) and g["id"] == tg[typ]), None)
        want = TYPE_DEFAULT_NAMES.get(typ, typ)
        if not g:
            g = next((g for g in L["groups"] if g["name"].lower() in (typ.lower(), want.lower())), None)
        if not g:
            g = {"id": _new_id(), "name": want, "color": PALETTE[len(L["groups"]) % len(PALETTE)]}
            L["groups"].append(g)
            L["members"][g["id"]] = []
        tg[typ] = g["id"]
        return g

    def followers(self, uid):
        return [u for u, c in self.ch.items() if c.get("stackOf") == uid]

    def move(self, uids, to, before=None):
        uids = [u for u in uids if u in self.ch]
        seen, out = set(), []
        for u in uids:
            for x in [u] + self.followers(u):
                if x not in seen:
                    seen.add(x); out.append(x)
        uids = [u for u in out if not ((cfg := self.dyn_cfg(self.ch[u]["deviceId"])) and cfg.get("group") != to and to != EXCLUDED)]
        moving = set(uids)
        if before and before in moving:
            d = self.members(to)
            i = d.index(before) if before in d else -1
            while 0 <= i < len(d) and d[i] in moving:
                i += 1
            before = d[i] if 0 <= i < len(d) else None
        for l in self.L["members"].values():
            for u in uids:
                if u in l:
                    l.remove(u)
        dest = self.members(to)
        at = dest.index(before) if before and before in dest else len(dest)
        dest[at:at] = uids

    def sort_list(self, gid, by):
        l = self.L["members"].get(gid)
        if not l:
            return
        pos = {u: i for i, u in enumerate(l)}
        info = self.L.get("knownInfo") or {}

        def c(u):
            return self.ch.get(u) or {"name": info.get(u, {}).get("name", u), "number": info.get(u, {}).get("number", ""),
                                      "source": info.get(u, {}).get("source", ""), "callsign": "", "favorite": False, "hd": False}
        def ordv(u):  # "My numbers" (layout.ord); unnumbered rows go last, in current order
            m = _NUM_RE.match(_jstr((self.L.get("ord") or {}).get(u)))
            return float(m.group(1)) if m else 1e12 + pos[u]
        keys = {
            "number": lambda u: (num_val(c(u)["number"]), _nat(c(u)["name"]), pos[u]),
            "name": lambda u: (_nat(c(u)["name"]), num_val(c(u)["number"]), pos[u]),
            "source": lambda u: (c(u)["source"].casefold(), num_val(c(u)["number"]), pos[u]),
            "callsign": lambda u: ((c(u)["callsign"] or c(u)["name"]).casefold(), num_val(c(u)["number"]), pos[u]),
            "favorite": lambda u: (0 if c(u)["favorite"] else 1, pos[u]),
            "hd": lambda u: (0 if c(u)["hd"] else 1, pos[u]),
            "mine": lambda u: (ordv(u), pos[u]),
        }
        if by == "reverse":
            l.reverse()
        elif by == "name-desc":
            l.sort(key=lambda u: (num_val(c(u)["number"]), pos[u]))
            l.sort(key=lambda u: _nat(c(u)["name"]), reverse=True)
        elif by in keys:
            l.sort(key=keys[by])

    # --- duplicates and stacks (ports of markStacks / markDuplicates)
    def better_key(self, c):
        return (self.prio.get(c["deviceId"], 9999), -int(bool(c["favorite"])), -int(bool(c["hd"])), num_val(c["number"]))

    def mark_dups(self):
        L = self.L
        mode = L.get("stackBy") or self.stack_found or "number"
        live = [c for c in self.ch.values() if not self.src_off(c) and not self.dyn_cfg(c["deviceId"])]
        groups = {}
        for c in self.ch.values():
            c["stackOf"] = None
        for c in live:
            st = _jstr(c["raw"].get("Station")) if c["raw"].get("Station") else ""
            key = ("g:" + st if st else None) if mode == "guide" else ("n:" + _jstr(c["number"]) if _jstr(c["number"]) else None)
            if key:
                groups.setdefault(key, []).append(c)
        for lst in groups.values():
            if len({c["deviceId"] for c in lst}) < 2:
                continue
            if mode == "number" and len({c["raw"].get("Station") for c in lst if c["raw"].get("Station")}) > 1:
                continue
            lst.sort(key=self.better_key)
            for c in lst[1:]:
                c["stackOf"] = lst[0]["uid"]
        not_dup = set(L.get("notDup") or [])
        live = [c for c in live if c["uid"] not in not_dup and not c["stackOf"]]
        parent = {c["uid"]: c["uid"] for c in live}
        stations = {c["uid"]: ({_jstr(c["raw"]["Station"])} if c["raw"].get("Station") else set()) for c in live}

        def find(u):
            while parent[u] != u:
                parent[u] = parent[parent[u]]
                u = parent[u]
            return u

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra == rb:
                return True
            sa, sb = stations[ra], stations[rb]
            if sa and sb and not (sa & sb):
                return False
            parent[rb] = ra
            sa |= sb
            return True

        def keys(c):
            out = []
            if c["raw"].get("Station"):
                out.append("st:" + _jstr(c["raw"]["Station"]))
            if c.get("tvgId"):
                out.append("tv:" + c["tvgId"].lower())
            if norm_name(c["name"]):
                out.append("nm:" + norm_name(c["name"]))
            return out
        by_key = {}
        for prefix in ("st:", "tv:", "nm:"):
            for c in live:
                for k in keys(c):
                    if not k.startswith(prefix):
                        continue
                    prev = by_key.setdefault(k, [])
                    distinct = {",".join(sorted(stations[find(o)])) for o in prev} - {""}
                    if prefix != "st:" and not c["raw"].get("Station") and len(distinct) > 1:
                        prev.append(c["uid"]); continue
                    for o in prev:
                        if union(c["uid"], o):
                            break
                    prev.append(c["uid"])
        sets = {}
        for c in live:
            sets.setdefault(find(c["uid"]), []).append(c)
        self.dup_set = {}
        for lst in sets.values():
            if len({c["deviceId"] for c in lst}) < 2:
                continue
            lst.sort(key=self.better_key)
            for c in lst:
                self.dup_set[c["uid"]] = lst

    def file_lower_copies(self, uids):
        self.mark_dups()
        keep = set(self.L.get("dupKeep") or [])
        moved = self.L.setdefault("dupMoved", {})
        n = 0
        for u in uids:
            lst = self.dup_set.get(u)
            if not lst:
                continue
            k = next((c for c in lst if c["uid"] in keep), lst[0])
            if k["uid"] == u or self.group_of(u) == EXCLUDED:
                continue
            self.move([u], EXCLUDED)
            moved[u] = k["uid"]
            n += 1
            self.log["new"] = [dict(x, group="Excluded", why=f"duplicate of {k['source']}'s copy") if x["uid"] == u else x for x in self.log["new"]]
        return n

    # --- channel data
    def load_channels(self):
        self.devices = self.get("/devices") or []
        self.prio = {d["DeviceID"]: i for i, d in enumerate(self.devices)}
        self.stack_found = None
        try:
            for k, v in (self.get("/settings") or {}).items():
                if re.search(r"stack", k, re.I) and isinstance(v, str) and re.search(r"guide|program|number|channel", v, re.I):
                    self.stack_found = "guide" if re.search(r"guide|program", v, re.I) else "number"
                    break
        except Exception:
            pass
        prev_known = self.L.get("known") or []
        excluded = set(self.L.get("excludedSources") or [])
        self.ch, self.hidden_uids, self.offline = {}, set(), []
        for dev in self.devices:
            did = dev["DeviceID"]
            try:
                lst = self.get(f"/devices/{urllib.parse.quote(did)}/channels", 60)
            except Exception:
                lst = None
            if not isinstance(lst, list) or (not lst and any(u.startswith(did + "|") for u in prev_known)):
                if did not in excluded:
                    self.offline.append(dev.get("FriendlyName") or did)
                continue
            hd = is_hdhr(dev)
            for chn in lst:
                cid = chn.get("ID") if chn.get("ID") is not None else chn.get("GuideNumber")
                uid = f"{did}|{_jstr(cid)}"
                gn, iid = chn.get("GuideNumber"), chn.get("ID")
                key = _jstr((gn if gn is not None else iid) if hd else (iid if iid is not None else gn))
                if chn.get("Hidden"):
                    self.hidden_uids.add(uid)
                    continue
                self.ch[uid] = {
                    "uid": uid, "key": key, "altKeys": [_jstr(v) for v in (iid, gn) if v is not None],
                    "number": _jstr(gn), "raw": chn,
                    "name": _first(chn.get("GuideName"), chn.get("CallSign"), chn.get("Callsign"), chn.get("Name"), _jstr(iid)),
                    "callsign": chn.get("CallSign") or chn.get("Callsign") or "",
                    "logo": chn.get("Logo") or chn.get("LogoURL") or chn.get("Image") or "",
                    "hd": bool(chn.get("HD")), "favorite": bool(chn.get("Favorite")),
                    "categories": (lambda v: v if isinstance(v, list) else [v])(_first(chn.get("Categories"), chn.get("Tags"), chn.get("Genres"), [])),
                    "source": dev.get("FriendlyName") or dev.get("Provider") or did, "deviceId": did, "hdhr": hd,
                    "m3uGroup": _jstr(next((chn[k] for k in ("GroupTitle", "Group", "group", "group-title") if chn.get(k) is not None), "")),
                    "m3uGenres": "",
                }

    def apply_m3u(self, entries, scope, station_only=False, chans=None):
        idx = {}

        def put(k, e):
            if k and not k.endswith(":") and k not in idx:
                idx[k] = e
        for e in entries:
            put("st:" + (e.get("station") or ""), e); put("id:" + e["id"].lower(), e); put("id:" + e["tvgId"].lower(), e)
            put("num:" + e["number"], e); put("name:" + e["name"].lower(), e); put("name:" + e["tvgName"].lower(), e)
        get = lambda k: None if k.endswith(":") else idx.get(k)
        for c in (chans or self.ch.values()):
            if not scope(c):
                continue
            r = c["raw"]
            e = get("st:" + _jstr(r.get("Station")))
            if not station_only:
                e = e or get("id:" + _jstr(r.get("ID")).lower()) or get("id:" + _jstr(r.get("Station")).lower()) \
                    or get("num:" + c["number"]) or get("name:" + c["name"].lower()) or get("name:" + c["callsign"].lower())
            if not e:
                continue
            if e.get("group"):
                c["m3uGroup"] = e["group"]
            if e.get("tvgId") and not station_only:
                c["tvgId"] = e["tvgId"]
            if e.get("genres"):
                c["m3uGenres"] = e["genres"]

    def load_categories(self, todo):
        for d in [d for d in self.devices if is_m3u(d)]:
            try:
                entries = m3u_for_device(self.dvr, d["DeviceID"])[0]
            except Exception:
                entries = []
            if not entries:
                continue
            did = d["DeviceID"]
            self.apply_m3u(entries, lambda c: c["deviceId"] == did)
            self.apply_m3u([e for e in entries if e.get("station")],
                           lambda c: not c["hdhr"] and c["deviceId"] != did and not c["m3uGroup"] and not c["m3uGenres"], True)
        if self.L.get("refM3U"):
            try:
                entries = parse_m3u(_http_get(self.L["refM3U"], 60))
                scope = lambda c: not c["hdhr"] and not c["m3uGroup"] and not c["m3uGenres"]
                self.apply_m3u([e for e in entries if e.get("station")], scope, True)
                self.apply_m3u([dict(e, id="", tvgId="", number="", station="") for e in entries], scope)
            except Exception as e:
                self.log["notes"].append(f"category playlist: {e}")
        if all(self.ch[u]["m3uGroup"] or self.ch[u]["m3uGenres"] for u in todo):
            return  # every new channel has a playlist category: no need for guide data
        try:
            profiles = guide_profiles(self.dvr).get("profiles") or []
        except Exception as e:
            self.log["notes"].append(f"guide data: {e}")
            profiles = []
        idx = {}
        for p in profiles:
            for k in p["keys"]:
                kk = str(k).lower()
                if kk and kk not in idx:
                    idx[kk] = p
        best = {}
        for c in self.ch.values():
            r = c["raw"]
            c["guide"] = next((idx.get(_jstr(v).lower()) for v in (r.get("Station"), r.get("ID"), c["number"], c["callsign"], c["name"])
                               if v is not None and v != "" and idx.get(_jstr(v).lower())), None)
            st = r.get("Station")
            if st and c["guide"] and (st not in best or c["guide"]["total"] > best[st]["total"]):
                best[st] = c["guide"]
        for c in self.ch.values():
            st = c["raw"].get("Station")
            if st and st in best:
                c["guide"] = best[st]
            c["guideType"] = type_from_guide(c["guide"]) if c.get("guide") else None

    # --- the run
    def run(self):
        L = self.L = read_layout()
        if not L or not L.get("groups") or not isinstance(L.get("known"), list):
            return self.result("skipped", "Open the app once first, so it can take a snapshot of your channels.")
        rev0 = L.get("rev") or 0
        self.load_channels()
        if self.offline:
            return self.result("skipped", f"Couldn't load channels from {', '.join(self.offline)}; will try again next time.")
        known = set(L["known"])
        info = L.setdefault("knownInfo", {})
        dropped = L.setdefault("droppedKeys", [])
        changed = False
        # ended channels of dynamic sources are forgotten; hidden channels don't exist
        for u in list(known):
            if u in self.ch:
                continue
            dev = u[:u.index("|")] if "|" in u else u
            if self.dyn_cfg(dev) or u in self.hidden_uids:
                if self.dyn_cfg(dev):
                    k = info.get(u, {}).get("key")
                    if k is not None and _jstr(k) not in dropped:
                        dropped.append(_jstr(k))
                    self.log["gone"].append({"uid": u, "name": info.get(u, {}).get("name", u), "source": info.get(u, {}).get("source", "")})
                known.discard(u)
                for l in L["members"].values():
                    if u in l:
                        l.remove(u); changed = True
        L["pendingNew"] = [u for u in (L.get("pendingNew") or []) if (u in self.ch or u in known) and not self.dyn_cfg(u.split("|")[0])]
        placed = {u for l in L["members"].values() for u in l}
        arrived = []
        for u, c in self.ch.items():
            if u in placed:
                continue
            self.members(UNSORTED).append(u); changed = True
            if u not in known and not self.dyn_cfg(c["deviceId"]):
                arrived.append(u)
        live_keys = {c["key"] for c in self.ch.values()}
        L["droppedKeys"] = [k for k in dropped if k not in live_keys][-1000:]
        # dynamic sources: their channels live in their group, kept sorted
        for dev, cfg in (L.get("dynamicSources") or {}).items():
            g = next((g for g in L["groups"] if g["id"] == cfg.get("group")), None)
            if not g:
                g = self.ensure_group(cfg.get("groupName") or next((d.get("FriendlyName") or dev for d in self.devices if d["DeviceID"] == dev), dev))
                cfg["group"] = g["id"]
            cfg["groupName"] = g["name"]
            target, excl = self.members(g["id"]), set(self.members(EXCLUDED))
            mine = [u for u, c in self.ch.items() if c["deviceId"] == dev]
            new_dyn = [u for u in mine if u not in known]
            for u in new_dyn:
                self.log["new"].append({"uid": u, "name": self.ch[u]["name"], "source": self.ch[u]["source"], "group": g["name"], "why": "event source"})
            elsewhere = [u for u in mine if u not in target and u not in excl]
            if elsewhere:
                self.move(elsewhere, g["id"])
            self.sort_list(g["id"], cfg.get("sort") or "number")
        for u in arrived:
            if u not in L["pendingNew"]:
                L["pendingNew"].append(u)
        self.sort_list(UNSORTED, "number")
        # file new arrivals by the rules (Settings → Auto-file new channels)
        if arrived:
            changed = True
            todo = [u for u in arrived if not self.src_off(self.ch[u])]
            for u in arrived:
                self.log["new"].append({"uid": u, "name": self.ch[u]["name"], "source": self.ch[u]["source"], "group": "Unsorted", "why": ""})
            if L.get("autoNew") is not False and todo:
                self.load_categories(todo)
                for u in todo:
                    c = self.ch[u]
                    r = guess_type(c)
                    if not r:
                        continue
                    g = self.ensure_group(r[0])
                    l = self.members(g["id"])
                    nums = [num_val(self.number_of(x)) for x in l]
                    before = None
                    if all(nums[i - 1] <= nums[i] for i in range(1, len(nums))):
                        before = next((x for x in l if num_val(self.number_of(x)) > num_val(c["number"])), None)
                    self.move([u], g["id"], before)
                    for x in self.log["new"]:
                        if x["uid"] == u:
                            x.update(group=g["name"], why=r[1])
                self.file_lower_copies(arrived)
        # snapshot (missing channels are left for the page to show)
        for u in self.ch:
            known.add(u)
        old = set(L["known"])
        L["known"] = [u for u in L["known"] if u in known] + [u for u in self.ch if u not in old]
        for u, c in self.ch.items():
            prev = info.get(u, {})
            info[u] = {"name": c["name"], "number": c["number"], "key": c["key"], "hdhr": c["hdhr"], "logo": c["logo"], "source": c["source"]}
            if prev.get("missing"):
                changed = True
        for u in list(info):
            if u not in known:
                del info[u]
        # save to the DVR, then commit the layout (unless the page changed it meanwhile)
        with _layout_lock:
            if ((read_layout() or {}).get("rev") or 0) != rev0:
                return self.result("skipped", "Your layout changed while updating; will try again next time.")
            self.save_collections()
            if changed or self.log["saved"]:
                L["lastAuto"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                write_layout(L)
        return self.result("ok", self.summary())

    def items_for(self, gids, override):
        items, used = [], set()
        for gid in gids:
            for uid in self.L["members"].get(gid, []):
                dev = uid.split("|")[0]
                if dev in (self.L.get("excludedSources") or []):
                    continue
                key = override.get(uid) or self.key_of(uid)[0]
                if key in used:
                    continue
                used.add(key)
                items.append(key)
        return items

    def save_collections(self):
        L = self.L
        if L.get("unsaved"):
            self.log["skipped"].append("you have unsaved changes in the app, so nothing was saved to the DVR (Save there when you're ready)")
            return
        colls = self.get("/dvr/collections/channels") or []
        name_of = lambda c: c.get("name") or c.get("title") or c.get("slug")
        main = next((c for c in colls if c.get("slug") == L.get("collection")), None)
        if not main and L.get("collectionName"):
            same = [c for c in colls if name_of(c) == L["collectionName"]]
            main = same[0] if len(same) == 1 else None
        if not main:
            self.log["skipped"].append("no collection is chosen in the app yet" if not L.get("collection")
                                       else "the collection you save to isn't on the DVR any more; open the app to pick one")
        # the exact item strings the main collection already uses (matchCollection in the page)
        by_key, by_alt, override = {}, {}, {}
        for u in list(self.ch) + [u for u in L["known"] if u not in self.ch]:
            k, alts = self.key_of(u)
            by_key.setdefault(k, u)
            for a in alts:
                by_alt.setdefault(a, u)
        for k in (main or {}).get("items") or []:
            k = _jstr(k)
            u = by_key.get(k) or by_alt.get(k)
            if u and u not in override:
                override[u] = k
        plan = []
        if main:
            gids = [g["id"] for g in L["groups"] if (g.get("saveTo") or "main") != "own"]
            if L.get("includeUnsorted") is not False:
                gids.append(UNSORTED)
            plan.append((main, self.items_for(gids, override)))
        for g in L["groups"]:
            if (g.get("saveTo") or "main") == "main" or g.get("collState") == "deleted":
                continue
            coll = next((c for c in colls if c.get("slug") == g.get("collSlug")), None)
            if not coll:
                self.log["skipped"].append(f"“{g.get('collName') or g['name']}” has no collection on the DVR yet (Save once in the app)")
                continue
            if main and coll.get("slug") == main.get("slug"):
                continue
            plan.append((coll, self.items_for([g["id"]], override)))
        last = L.setdefault("lastSaved", {})
        for coll, items in plan:
            slug, name = coll["slug"], name_of(coll)
            try:
                fresh = self.get(f"/dvr/collections/channels/{urllib.parse.quote(slug)}") or coll
            except Exception:
                fresh = coll
            cur = [_jstr(x) for x in fresh.get("items") or []]
            if slug not in last:
                self.log["skipped"].append(f"“{name}” hasn't been saved from the app yet")
                continue
            if cur != last[slug]:
                self.log["skipped"].append(f"“{name}” was changed in Channels since the app last saved it, so it wasn't overwritten")
                continue
            if items == cur:
                continue
            self.put(f"/dvr/collections/channels/{urllib.parse.quote(slug)}", dict(fresh, items=items))
            last[slug] = items
            self.log["saved"].append({"name": name, "items": len(items), "added": len(set(items) - set(cur)), "removed": len(set(cur) - set(items))})

    def summary(self):
        lg, parts = self.log, []
        lin = [x for x in lg["new"] if x.get("why") != "event source"]
        ev = [x for x in lg["new"] if x.get("why") == "event source"]
        if lin:
            parts.append(f"{len(lin)} new channel{'s' if len(lin) != 1 else ''}")
        if ev or lg["gone"]:
            parts.append(f"events: {len(ev)} added, {len(lg['gone'])} ended")
        if lg["saved"]:
            parts.append("saved " + ", ".join(f"“{s['name']}”" for s in lg["saved"]))
        if lg["skipped"]:
            parts.append(f"{len(lg['skipped'])} not saved")
        return "; ".join(parts) if parts else "No changes"

    def result(self, status, summary):
        return {"status": status, "summary": summary, **self.log}


def parse_every(v):
    """'off' / '0' → 0; '90' or '90m' → 90; '6h' → 360; '1d' → 1440. Minutes."""
    v = str(v or "").strip().lower()
    if v in ("", "off", "no", "false", "never", "0"):
        return 0
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(m|min|mins|minutes?|h|hr|hrs|hours?|d|days?)?$", v)
    if not m:
        raise ValueError(f"can't read update interval {v!r} (try 30m, 1h, 6h, off)")
    n = float(m.group(1)) * {"h": 60, "d": 1440}.get((m.group(2) or "m")[0], 1)
    return max(5, int(n)) if n else 0


class Scheduler:
    DEFAULT_EVERY = 60

    def __init__(self, dvr):
        self.dvr = dvr
        self.running = None
        self.started = time.time()
        env = os.environ.get("LINEUP_UPDATE_EVERY")
        try:
            self.env_every = parse_every(env) if env is not None else None
        except ValueError as e:
            print(f"Warning: {e}; using {self.DEFAULT_EVERY} minutes.", file=sys.stderr)
            self.env_every = None

    def every(self):
        st = read_state()
        if st.get("every") is not None:
            return int(st["every"]), "app"
        if self.env_every is not None:
            return self.env_every, "env"
        return self.DEFAULT_EVERY, "default"

    def next_at(self):
        every, _ = self.every()
        if not every:
            return None
        last = (read_state().get("history") or [{}])[0].get("finished")
        base = last if last and last > self.started else self.started - every * 60 + 120  # first check 2 min after start
        return base + every * 60

    def status(self):
        st, (every, src) = read_state(), self.every()
        lay = read_layout() or {}
        return {"every": every, "everyFrom": src, "next": self.next_at(), "running": self.running,
                "history": (st.get("history") or [])[:20], "now": time.time(), "rev": lay.get("rev") or 0}

    def run(self, trigger):
        if not _run_lock.acquire(blocking=False):
            return None
        self.running = {"trigger": trigger, "started": time.time()}
        t0 = time.time()
        try:
            try:
                rec = Updater(self.dvr).run()
            except Exception as e:
                rec = {"status": "error", "summary": f"{type(e).__name__}: {e}"[:300]}
            rec.update(trigger=trigger, started=t0, finished=time.time())
            st = read_state()
            st["history"] = ([rec] + (st.get("history") or []))[:50]
            write_state(st)
            print(f"Update ({trigger}): {rec['status']}: {rec['summary']}", flush=True)
            return rec
        finally:
            self.running = None
            _run_lock.release()

    def loop(self):
        while True:
            time.sleep(15)
            n = self.next_at()
            if n and time.time() >= n:
                self.run("schedule")

    def start(self):
        threading.Thread(target=self.loop, daemon=True, name="lineup-scheduler").start()
