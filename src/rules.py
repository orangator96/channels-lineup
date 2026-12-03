# ---------------------------------------------------------------- Rules
# Where a channel goes is decided by layout["rules"]: one list of rules, each belonging to a group.
# The built-in categories are just the default rules (seeded from the tables above); they are stored and
# edited like any other. See DESIGN.md → Rules.

RULE_KINDS = ("custom", "networks", "names", "playlist", "guide", "language", "categories")
# Playlist group titles that say nothing about content (quality tags, catch-alls): never made into groups
GENERIC_PLAYLIST = re.compile(r"^(undefined|none|other|others|misc|miscellaneous|all|channels?|general|default|uncategori[sz]ed|unknown|live|live tv|tv|fast|free|hd|sd|fhd|uhd|4k|8k|hevc|h\.?26[45]|1080p?|720p?|backup)$", re.I)
_META = re.compile(r"([.^$*+?{}\[\]\\|()])")


def term_frag(t):
    """A term as a regex fragment: /like this/ is a pattern, anything else is literal text."""
    t = str(t)
    if len(t) > 2 and t.startswith("/") and t.endswith("/"):
        return t[1:-1]
    return _META.sub(r"\\\1", t)


def compile_terms(mode, terms):
    body = "|".join(term_frag(t) for t in terms if str(t).strip())
    if not body:
        return None
    pat = {"word": r"\b(%s)(?![a-z])", "prefix": r"\b(%s)", "exact": r"^(%s)$"}.get(mode, "%s") % body
    return re.compile(pat, re.I)


def _split_alts(body):
    out, depth, cls, cur, i = [], 0, False, "", 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            cur += body[i:i + 2]; i += 2; continue
        if ch == "[":
            cls = True
        elif ch == "]":
            cls = False
        elif not cls and ch == "(":
            depth += 1
        elif not cls and ch == ")":
            depth -= 1
        if ch == "|" and depth == 0 and not cls:
            out.append(cur); cur = ""
        else:
            cur += ch
        i += 1
    out.append(cur)
    return out


def pattern_terms(p):
    """Turn one of the built-in patterns into (mode, terms) that compile back to the same pattern."""
    for mode, rx in (("word", r"\\b\((.*)\)\(\?!\[a-z\]\)"), ("prefix", r"\\b\((.*)\)"), ("exact", r"\^\((.*)\)\$")):
        m = re.fullmatch(rx, p)
        if m:
            body = m.group(1)
            break
    else:
        mode, body = "contains", p
    terms = []
    for a in _split_alts(body):
        plain = re.sub(r"\\(.)", r"\1", a)  # as literal text, if it is literal text
        terms.append(plain if _META.sub(r"\\\1", plain) == a else "/" + a + "/")
    return mode, terms


def _seed_rules():
    """The default rules, in the built-in tables' order. Each: kind, type (which default group), mode, terms, flags."""
    seeds = [{"kind": "networks", "type": "Locals", **dict(zip(("mode", "terms"), pattern_terms(NETWORK_RE.pattern)))}]
    for t, rx in TYPE_RULES:
        seeds.append(dict({"kind": "names", "type": t}, **dict(zip(("mode", "terms"), pattern_terms(rx.pattern))),
                          **({"antenna": False} if t == "Entertainment" else {})))
    for t, rx in GENRE_RULES:
        seeds.append({"kind": "playlist", "type": t, **dict(zip(("mode", "terms"), pattern_terms(rx.pattern)))})
    for t, rx in GUIDE_RULES:
        seeds.append(dict({"kind": "guide", "type": t}, **dict(zip(("mode", "terms"), pattern_terms(rx.pattern))),
                          **({"outright": True} if t in ("Movies", "Sports") else {})))
    seeds.append({"kind": "language", "type": "Spanish", "mode": "exact", "terms": ["es"]})
    for t, words in (("News", ["news"]), ("Sports", ["sport"]), ("Movies", ["movie", "film"]),
                     ("Kids & Family", ["kid", "child", "family", "animation"]), ("Music", ["music"])):
        seeds.append({"kind": "categories", "type": t, "mode": "contains", "terms": words})
    for i, r in enumerate(seeds):
        r["default"] = f"{r['kind']}:{r['type']}"
        r["seed"] = i
    # the seeded rules must file exactly like the tables they came from
    src = dict({f"names:{t}": rx for t, rx in TYPE_RULES}, **{f"playlist:{t}": rx for t, rx in GENRE_RULES},
               **{f"guide:{t}": rx for t, rx in GUIDE_RULES}, **{"networks:Locals": NETWORK_RE})
    for r in seeds:
        if r["default"] in src:
            assert compile_terms(r["mode"], r["terms"]).pattern == src[r["default"]].pattern, r["default"]
    return seeds


SEED_RULES = _seed_rules()
SEED_BY_KEY = {r["default"]: r for r in SEED_RULES}
_seed_hash = lambda r: hashlib.sha1(json.dumps([r["mode"], r["terms"]]).encode()).hexdigest()[:10]

# Custom conditions: field → (label for "why", test)
def _share(c, text):
    g = c.get("guide") or {}
    tot = g.get("total") or 0
    if not tot:
        return 0
    return sum(v for k, v in (g.get("cats") or {}).items() if text.lower() in k.lower()) / tot


COND_FIELDS = {
    "name": ("name contains", lambda c, v, x: v.lower() in f"{c['name']} {c['callsign']}".lower()),
    "source": ("source is", lambda c, v, x: c["deviceId"] == v),
    "playlist": ("playlist group contains", lambda c, v, x: v.lower() in f"{c.get('m3uGroup', '')} {c.get('m3uGenres', '')}".lower()),
    "guide": ("guide airs", lambda c, v, x: _share(c, v) * 100 >= float(x or 50)),
    "station": ("Gracenote ID is", lambda c, v, x: _jstr(c["raw"].get("Station")) in [s.strip() for s in str(v).split(",") if s.strip()]),
    "number": ("channel number between", lambda c, v, x: (num_val(v) if str(v).strip() else -1e18) <= num_val(c["number"]) <= (num_val(x) if str(x or "").strip() else 1e18)),
    "antenna": ("antenna channel", lambda c, v, x: bool(c["hdhr"]) == (str(v).lower() not in ("no", "false", "0"))),
    "affiliate": ("affiliate contains", lambda c, v, x: v.lower() in _jstr(_first(c["raw"].get("Affiliate"), c["raw"].get("affiliate"), c["raw"].get("AffiliateName"), "")).lower()),
    "hd": ("HD", lambda c, v, x: bool(c.get("hd")) == (str(v).lower() not in ("no", "false", "0"))),
    "category": ("DVR category contains", lambda c, v, x: v.lower() in " ".join(_jstr(z) for z in c.get("categories") or []).lower()),
}


def cond_text(cd, names_of_sources=None):
    f, v, x = cd.get("field"), cd.get("value", ""), cd.get("value2", "")
    if f == "guide":
        return f"guide airs {x or 50}%+ “{v}”"
    if f == "number":
        return f"channel number {v or '…'}–{x or '…'}"
    if f in ("antenna", "hd"):
        return ("" if str(v).lower() not in ("no", "false", "0") else "not ") + COND_FIELDS[f][0]
    if f == "source" and names_of_sources:
        v = names_of_sources.get(v, v)
    return f"{COND_FIELDS.get(f, (f,))[0]} “{v}”"


class Rules:
    """layout["rules"] compiled for matching. Evaluation order within each kind: your own rules first (in
    board order of their groups, then list order), then the default rules in their built-in order."""

    def __init__(self, L, devices=()):
        self.L = L
        self.vague = set()  # (deviceId, group title) pairs that cover a whole source: a label, not a category
        self.group_ids = [g["id"] for g in L["groups"]]
        self.src_names = {d["DeviceID"]: d.get("FriendlyName") or d["DeviceID"] for d in devices}
        pos = {g: i for i, g in enumerate(self.group_ids)}
        by_kind = {k: [] for k in RULE_KINDS}
        for i, r in enumerate(L.get("rules") or []):
            if r.get("group") not in pos or r.get("kind") not in by_kind or r.get("off"):
                continue
            order = (1, r.get("seed", 0), 0) if r.get("default") else (0, pos[r["group"]], i)
            item = dict(r, _order=order, _rx=None if r["kind"] == "custom" else compile_terms(r.get("mode", "word"), r.get("terms") or []))
            if r["kind"] == "custom" or item["_rx"]:
                by_kind[r["kind"]].append(item)
        for k in by_kind:
            by_kind[k].sort(key=lambda r: r["_order"])
        self.k = by_kind
        self.antenna_group = L.get("antennaGroup") if L.get("antennaGroup") in pos else None

    def first(self, kind, text, **flt):
        for r in self.k[kind]:
            if any(r.get(f, True) is not v for f, v in flt.items()):
                continue
            m = r["_rx"].search(text)
            if m:
                return r, m
        return None, None

    def custom(self, c):
        for r in self.k["custom"]:
            conds = [cd for cd in r.get("conds") or [] if cd.get("field") in COND_FIELDS]
            if not conds:
                continue
            test = lambda cd: COND_FIELDS[cd["field"]][1](c, str(cd.get("value", "")), cd.get("value2"))
            try:
                ok = any(map(test, conds)) if r.get("when") == "any" else all(map(test, conds))
            except Exception:
                ok = False
            if ok:
                return r, (" or " if r.get("when") == "any" else " and ").join(cond_text(cd, self.src_names) for cd in conds)
        return None, None

    def guide_type(self, c):
        """The group this channel's guide content points to, and its share of the next 24h."""
        g = c.get("guide")
        if not g or not g.get("total"):
            return None
        total = g["total"]
        for r in self.k["language"]:
            for lang in r.get("terms") or []:
                share = (g.get("langs") or {}).get(lang, 0) / total
                if share >= 0.5:
                    return {"gid": r["group"], "share": share}
        rules = self.k["guide"]
        score, order = {}, {}
        for i, r in enumerate(rules):
            order.setdefault(r["group"], i)
        for cat, sec in (g.get("cats") or {}).items():
            if not re.match(r"^sports (non-)?event$", cat, re.I) and GUIDE_SKIP.search(cat):
                continue
            r = next((r for r in rules if r["_rx"].search(cat)), None)
            if r:
                score[r["group"]] = max(score.get(r["group"], 0), 0) + sec
        for r in rules:
            if r.get("outright") and score.get(r["group"], 0) / total >= 0.5:
                return {"gid": r["group"], "share": score[r["group"]] / total}
        if not score:
            return None
        gid, sec = sorted(score.items(), key=lambda kv: (-kv[1], order.get(kv[0], 1e9)))[0]
        share = min(1, sec / total)
        return {"gid": gid, "share": share} if share >= 0.35 else None

    def map_label(self, text):
        if not text:
            return None, None
        for part in [x.strip() for x in re.split(r"[;|,/]", str(text)) if x.strip()]:
            r, m = self.first("playlist", part)
            if r:
                return r, m
        return None, None

    def guess(self, c, as_is=False):
        """Where the rules put this channel: ({"gid": id} or {"name": new group}, why), or None."""
        G = lambda gid, why: ({"gid": gid}, why)
        r, why = self.custom(c)
        if r:
            return G(r["group"], f"your rule for “{self.gname(r['group'])}”: {why}")
        hay = f"{c['name']} {c['callsign']}"
        if c["hdhr"]:
            aff = str(_first(c["raw"].get("Affiliate"), c["raw"].get("affiliate"), c["raw"].get("AffiliateName"), "") or "").strip()
            if aff:
                r, m = self.first("networks", aff)
                if r:
                    return G(r["group"], f"antenna: {aff} affiliate")
                r, m = self.first("names", aff, antenna=True)
                if r:
                    return G(r["group"], f"antenna: {aff} network")
            r, m = self.first("names", hay, antenna=True)
            if r:
                return G(r["group"], f"antenna, name matches “{m.group(0)}”")
            r, m = self.first("networks", hay)
            if r:
                return G(r["group"], f"antenna: {m.group(1).upper()} station")
            gt = self.guide_type(c)
            if gt and gt["share"] >= 0.55:
                return G(gt["gid"], f"antenna, guide data: {round(100 * gt['share'])}% of the next 24h")
            if self.antenna_group:
                return G(self.antenna_group, "antenna channel, no network or content match")
            return None
        grp, gen = c.get("m3uGroup") or "", c.get("m3uGenres") or ""
        if grp or gen:
            if as_is and grp:
                return {"name": first_group(grp)}, f"M3U group “{grp}”"
            r, m = self.map_label(grp)
            if not r:
                r, m = self.map_label(gen)
            if r:
                return G(r["group"], f"M3U group “{grp}”" if grp else f"M3U genres “{gen}”")
            if (grp and self.L.get("playlistGroups") is not False and not GENERIC_PLAYLIST.match(first_group(grp).strip())
                    and (c.get("deviceId"), grp) not in self.vague):
                return {"name": first_group(grp)}, f"M3U group “{grp}”"
        gt = self.guide_type(c)
        if gt:
            return G(gt["gid"], f"guide data: {round(100 * gt['share'])}% of the next 24h")
        cats = " ".join(_jstr(x) for x in c.get("categories") or []).lower()
        if cats:
            r, m = self.first("categories", cats)
            if r:
                return G(r["group"], "channel categories from the DVR")
        r, m = self.first("names", hay)
        if r:
            return G(r["group"], f"name matches “{m.group(0)}”")
        return None

    def gname(self, gid):
        return next((g["name"] for g in self.L["groups"] if g["id"] == gid), "?")


def seed_layout_rules(L):
    """Give a layout the default rules (new layouts, and layouts from before rules existed), and keep unedited
    default rules in step with the current defaults."""
    groups = L["groups"]
    by_id = {g["id"]: g for g in groups}
    if not isinstance(L.get("rules"), list):
        tg = L.get("typeGroups") or {}

        def gid_for(t):
            if tg.get(t) in by_id:
                return tg[t]
            want = TYPE_DEFAULT_NAMES.get(t, t).lower()
            return next((g["id"] for g in groups if g["name"].lower() in (t.lower(), want)), None)
        L["rules"] = []
        for s in SEED_RULES:
            gid = gid_for(s["type"])
            if gid:
                by_id[gid].setdefault("defaultType", s["type"])
                L["rules"].append(dict({k: v for k, v in s.items() if k not in ("type",)}, id=_new_id(), group=gid, hash=_seed_hash(s)))
        if "antennaGroup" not in L:
            L["antennaGroup"] = gid_for("Locals")
    L["rules"] = [r for r in L["rules"] if r.get("group") in by_id]  # a deleted group takes its rules with it
    if L.get("antennaGroup") not in by_id:
        L["antennaGroup"] = None
    for r in L["rules"]:
        s = SEED_BY_KEY.get(r.get("default") or "")
        if not s:
            continue
        r["seed"] = s["seed"]
        if not r.get("edited"):  # unedited: follow the current defaults
            r.update(mode=s["mode"], terms=list(s["terms"]), hash=_seed_hash(s))
            for f in ("antenna", "outright"):
                if f in s:
                    r[f] = s[f]
        r["newerDefault"] = bool(r.get("edited") and r.get("hash") != _seed_hash(s))
    return L


def default_rules_for(gid, L):
    """The default rules a group started with (Rules… → Restore defaults)."""
    g = next((g for g in L["groups"] if g["id"] == gid), None)
    t = (g or {}).get("defaultType")
    return [dict({k: v for k, v in s.items() if k != "type"}, id=_new_id(), group=gid, hash=_seed_hash(s))
            for s in SEED_RULES if t and s["type"] == t]
