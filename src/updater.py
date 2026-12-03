# ---------------------------------------------------------------- Background update
# A Python port of what the page does on load when channels have appeared or gone:
#   reconcile() → enforceDynamic() → placeNewArrivals() → fileLowerCopies() → save.
# Missing (removed) channels are left for the page to show; nothing is ever dropped from a collection
# except ended channels of dynamic (event) sources, exactly as the page does.

UNSORTED, EXCLUDED = "__unsorted", "__excluded"
TYPE_DEFAULT_NAMES = {"Locals": "Local Stations"}
STATE_FILE = os.path.join(DATA_DIR, "lineup_state.json")
_layout_lock = threading.RLock()     # guards channels_layout.json (page PUTs and the updater)
_run_lock = threading.Lock()         # one update at a time


# ---------------------------------------------------------------- Filing rules (the only copy)
# Channel-name rules, in priority order: first match wins (Entertainment last: it names networks).
TYPE_RULES = [
    ('News', re.compile(r"\b(news|cnn|hln|msnbc|cnbc|fox business|bloomberg|bbc|c-?span|newsmax|newsnation|weather|accuweather|abc news|cbs news|nbc news|sky news|al jazeera|euronews|france 24|dw|i24|cheddar|reuters|scripps news|livenow|court tv|nhk)(?![a-z])", re.I)),
    ('Sports', re.compile(r"\b(espn|sec network|acc ?n|big ten|btn|fs1|fs2|fox sports|nfl|nba|mlb|nhl|golf|tennis|bein|cbs sports|nbc sports|sportsnet|stadium|wwe|ufc|olympic|racing|motor ?trend|speed|outdoor channel|sportsman|fubo sports|pac-?12|longhorn|marquee|yes network|nesn|msg|bally|sny|root sports|redzone|willow|dazn|pga|fight|boxing|horse|tvg|fanduel)(?![a-z])", re.I)),
    ('Movies', re.compile(r"\b(hbo|cinemax|max|showtime|starz|encore|tcm|turner classic|amc|ifc|sundance|fxm|fx movie|movie|movies|cinema|mgm|epix|flix|hallmark movies|lifetime movie|lmn|retroplex|indieplex|sony movie|great american|reelz|film|grit)(?![a-z])", re.I)),
    ('Kids & Family', re.compile(r"\b(disney|nick|nickelodeon|nicktoons|teennick|cartoon|boomerang|pbs kids|universal kids|babyfirst|baby|kids|discovery family|toons|sprout|ryan|pocket\.?watch|lego|sesame|pok[eé]mon|duck ?tv)(?![a-z])", re.I)),
    ('Music', re.compile(r"\b(mtv|vh1|cmt|music|stingray|bet jams|revolt|axs|vevo|qello|qwest|radio|hits|country|jazz|classical|karaoke)(?![a-z])", re.I)),
    ('Documentary & Learning', re.compile(r"\b(discovery|history|nat ?geo|national geographic|science|smithsonian|animal planet|military|ahc|american heroes|investigation|id\b|curiosity|magellan|pbs|create|world channel|nasa|love nature|wild|documentar)", re.I)),
    ('Lifestyle', re.compile(r"\b(hgtv|food|cooking|travel|tlc|diy|magnolia|bravo|e!|lifetime|oxygen|own|we tv|wetv|hallmark|up tv|fyi|tastemade|bon app[eé]tit|home|garden|fashion|style|real ?estate|ion|qvc|hsn|shop)(?![a-z])", re.I)),
    ('Spanish', re.compile(r"\b(univision|telemundo|unimas|galavision|estrella|azteca|cnn en espa[ñn]ol|espn deportes|tudn|fox deportes|discovery en espa[ñn]ol|universo|canal|cine|novelas|latino|espa[ñn]ol|en vivo|pura|vix)(?![a-z])", re.I)),
    ('Religious', re.compile(r"\b(ewtn|tbn|daystar|church|gospel|god|faith|catholic|christian|bible|byu|inspiration|jewish|hillsong)(?![a-z])", re.I)),
    ('Classic TV', re.compile(r"\b(me ?tv|metv|antenna|cozi|decades|buzzr|catchy|retro|classic|tv land|heroes & icons|h&i|story television|rewind|start tv|movies!|charge|comet|laff|bounce|court tv mystery|ion mystery|dabl|gettv|circle)(?![a-z])", re.I)),
    ('Entertainment', re.compile(r"\b(usa|tnt|tbs|fx|fxx|syfy|a&e|paramount|comedy|e!|freeform|bet|vice|trutv|cw|abc|cbs|nbc|fox|mynetwork|pop|ovation|bravo|logo|reelz|game show|gsn|nat|adult swim|tv one|cleo)(?![a-z])", re.I)),
]
# Generic words that show up in M3U group-title / tvc-guide-genres values
GENRE_RULES = [
    ('Locals', re.compile(r"^(local|locals|antenna|ota|over the air|local channels|local stations)$", re.I)),
    ('News', re.compile(r"news|weather|politic|business|finance", re.I)),
    ('Sports', re.compile(r"sport|football|soccer|basketball|baseball|hockey|racing|fight|ppv|league", re.I)),
    ('Kids & Family', re.compile(r"kid|child|family|cartoon|anim|junior|teen", re.I)),
    ('Movies', re.compile(r"movie|film|cinema|premium", re.I)),
    ('Music', re.compile(r"music|radio|concert", re.I)),
    ('Documentary & Learning', re.compile(r"docu|science|nature|history|learn|educat|knowledge|discover", re.I)),
    ('Lifestyle', re.compile(r"lifestyle|food|cook|home|travel|reality|shopping|fashion|outdoor", re.I)),
    ('Spanish', re.compile(r"spanish|latino|latin|espa[ñn]ol|en espa|hispan", re.I)),
    ('Religious', re.compile(r"relig|faith|christian|gospel|church|spiritual", re.I)),
    ('Classic TV', re.compile(r"classic|retro|vintage|oldies|westerns?", re.I)),
    ('Entertainment', re.compile(r"entertain|comedy|drama|series|general|variety|crime|mystery|game show|tv shows?", re.I)),
]
# Gracenote guide categories/genres -> type
GUIDE_RULES = [
    ('Movies', re.compile(r"^(movie|feature film|tv movie|short film)$", re.I)),
    ('Sports', re.compile(r"sport", re.I)),
    ('News', re.compile(r"news|weather|public affairs|politic|business|consumer|law", re.I)),
    ('Kids & Family', re.compile(r"child|animated|anime|cartoon|kids|family", re.I)),
    ('Music', re.compile(r"music|concert", re.I)),
    ('Documentary & Learning', re.compile(r"documentary|science|nature|history|educational|biography|technology|animals|environment|military", re.I)),
    ('Lifestyle', re.compile(r"cooking|food|home|garden|travel|reality|shopping|fashion|auto|outdoor|fishing|hunting|house|how-to|health|fitness|exercise|parenting|self improvement", re.I)),
    ('Religious', re.compile(r"religio|spiritual", re.I)),
    ('Entertainment', re.compile(r"comedy|drama|sitcom|crime|mystery|suspense|action|adventure|game show|talk|soap|variety|horror|science fiction|fantasy|romance|western|thriller|awards|entertainment|standup", re.I)),
]
GUIDE_SKIP = re.compile(r"^(series|special|episode|paid programming|sports non-event|sports event|miniseries|theatre event)$", re.I)
# broadcast networks; digits may follow ("FOX28", "CBS12"), letters may not ("Foxtel", "Ionic")
NETWORK_RE = re.compile(r"\b(abc|cbs|nbc|fox|pbs|cw|my ?network ?tv|mntv|mytv|ion|telemundo|univision|unimas)(?![a-z])", re.I)
PALETTE = ["#4f8cff","#3ecf8e","#f5a524","#ef5b5b","#b67cff","#2fc6d6","#ff7ab6","#a3d35a","#ff9156","#8f9bb3","#5ad1a3","#e3c65b"]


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


def first_group(g):
    return str(g or "").split(";")[0].strip()


def _new_id():
    import random
    return "g" + "".join(random.choice("0123456789abcdefghijklmnopqrstuvwxyz") for _ in range(7))


BACKUP_DIR = os.path.join(DATA_DIR, "backups")
BACKUPS_KEPT = 10


def _backup_file(slug):
    return os.path.join(BACKUP_DIR, re.sub(r"[^A-Za-z0-9_.-]", "_", slug) + ".json")


def read_backups(slug):
    try:
        with open(_backup_file(slug)) as f:
            return json.load(f)
    except Exception:
        return []


def backup_collection(slug, name, items):
    """Keep what a collection held before the app overwrites it (newest first, the last few per collection)."""
    items = [_jstr(x) for x in items or []]
    old = read_backups(slug)
    if old and old[0]["items"] == items:
        return
    os.makedirs(BACKUP_DIR, exist_ok=True)
    tmp = _backup_file(slug) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(([{"at": time.time(), "name": name, "items": items}] + old)[:BACKUPS_KEPT], f)
    os.replace(tmp, _backup_file(slug))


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


def guide_summary(g):
    if not g or not g.get("total"):
        return ""
    cats = [(c, v) for c, v in (g.get("cats") or {}).items() if not GUIDE_SKIP.search(c) or re.search(r"sports", c, re.I)]
    cats.sort(key=lambda kv: (-kv[1], kv[0].lower()))
    return ", ".join(f"{round(100 * v / g['total'])}% {c}" for c, v in cats[:4])


class Snapshot:
    """Every channel on the DVR, with what's known about it: playlist groups, guide data and the category
    the rules give it. Built from the DVR on page load / Reload channels / a scheduled update; nothing in it
    is stored, so it can always be rebuilt."""

    def __init__(self, dvr):
        self.dvr = dvr
        self.guide_loaded = False
        self.guide_info = None
        self.m3u_summary = self.ref_summary = ""
        self.lock = threading.Lock()

    def get(self, path, timeout=30):
        return json.loads(_http_get(self.dvr + path, timeout) or "null")

    def load(self, layout):
        """Channels plus playlist categories (no guide data yet: see load_guide)."""
        L = layout or {}
        self._t0 = time.time()
        self.devices = self.get("/devices") or []
        self.prio = {d["DeviceID"]: i for i, d in enumerate(self.devices)}
        self.stack_found, self.priority_raw = None, {}
        try:
            st = self.get("/settings") or {}
            for k, v in st.items():
                m = re.match(r"^device\.priority\.(.+)$", k)
                if m:
                    try:
                        self.priority_raw[m.group(1)] = float(v)
                    except (TypeError, ValueError):
                        pass
            for k, v in st.items():
                if re.search(r"stack|merge_mode", k, re.I) and isinstance(v, str) and re.search(r"guide|program|number|channel", v, re.I):
                    self.stack_found = {"key": k, "value": "guide" if re.search(r"guide|program", v, re.I) else "number"}
                    break
        except Exception:
            pass
        prev_known = L.get("known") or []
        self.ch, self.hidden_uids, self.hidden_keys, self.offline = {}, set(), set(), {}
        lists = {}

        def fetch(did):
            try:
                lists[did] = self.get(f"/devices/{urllib.parse.quote(did)}/channels", 60)
            except Exception:
                lists[did] = None
        ts = [threading.Thread(target=fetch, args=(d["DeviceID"],)) for d in self.devices]
        [t.start() for t in ts]; [t.join() for t in ts]
        for dev in self.devices:
            did = dev["DeviceID"]
            lst = lists.get(did)
            if not isinstance(lst, list) or (not lst and any(u.startswith(did + "|") for u in prev_known)):
                self.offline[did] = dev.get("FriendlyName") or did
                continue
            hd = is_hdhr(dev)
            for chn in lst:
                cid = chn.get("ID") if chn.get("ID") is not None else chn.get("GuideNumber")
                uid = f"{did}|{_jstr(cid)}"
                gn, iid = chn.get("GuideNumber"), chn.get("ID")
                key = _jstr((gn if gn is not None else iid) if hd else (iid if iid is not None else gn))
                if chn.get("Hidden"):  # hidden on the DVR = treated as if it doesn't exist
                    self.hidden_uids.add(uid)
                    self.hidden_keys.update(_jstr(v) for v in (key, iid, gn) if v is not None)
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
                    "m3uGenres": "", "m3uDesc": "", "tvgId": "", "guide": None,
                }
                self.ch[uid]["normName"] = norm_name(self.ch[uid]["name"])  # what duplicate matching compares
        self.load_m3u()
        if L.get("refM3U"):
            self.load_ref(L["refM3U"])

    def apply_m3u(self, entries, scope, station_only=False):
        idx = {}

        def put(k, e):
            if k and not k.endswith(":") and k not in idx:
                idx[k] = e
        for e in entries:
            put("st:" + (e.get("station") or ""), e); put("id:" + e["id"].lower(), e); put("id:" + e["tvgId"].lower(), e)
            put("num:" + e["number"], e); put("name:" + e["name"].lower(), e); put("name:" + e["tvgName"].lower(), e)
        get = lambda k: None if k.endswith(":") else idx.get(k)
        matched = with_group = 0
        for c in self.ch.values():
            if not scope(c):
                continue
            r = c["raw"]
            e = get("st:" + _jstr(r.get("Station")))
            if not station_only:
                e = e or get("id:" + _jstr(r.get("ID")).lower()) or get("id:" + _jstr(r.get("Station")).lower()) \
                    or get("num:" + c["number"]) or get("name:" + c["name"].lower()) or get("name:" + c["callsign"].lower())
            if not e:
                continue
            matched += 1
            if e.get("group"):
                c["m3uGroup"] = e["group"]
            if e.get("tvgId") and not station_only:
                c["tvgId"] = e["tvgId"]
            if e.get("description") and not c["m3uDesc"]:
                c["m3uDesc"] = e["description"]
            if e.get("genres"):
                c["m3uGenres"] = e["genres"]
            if c["m3uGroup"] or c["m3uGenres"]:
                with_group += 1
        return matched, with_group

    def load_m3u(self):
        devs = [d for d in self.devices if is_m3u(d)]
        res = {}

        def fetch(did):
            try:
                res[did] = m3u_for_device(self.dvr, did)[0]
            except Exception:
                res[did] = []
        ts = [threading.Thread(target=fetch, args=(d["DeviceID"],)) for d in devs]
        [t.start() for t in ts]; [t.join() for t in ts]
        with_group, misses = 0, []
        for d in devs:
            did, entries = d["DeviceID"], res.get(d["DeviceID"]) or []
            if not entries:
                misses.append(d.get("FriendlyName") or did)
                continue
            with_group += self.apply_m3u(entries, lambda c: c["deviceId"] == did)[1]
            # same Gracenote station on another source (e.g. native TVE) → borrow the category
            self.apply_m3u([e for e in entries if e.get("station")],
                           lambda c: not c["hdhr"] and c["deviceId"] != did and not c["m3uGroup"] and not c["m3uGenres"], True)
        self.m3u_summary = (f"Read M3U groups for {with_group} channel{'' if with_group == 1 else 's'}" if devs else "") + \
            (f" · couldn't read: {', '.join(misses)}" if misses else "")
        self.m3u_misses = misses
        log(f"Read {len(self.ch)} channels from {len(self.devices)} sources in {(time.time() - getattr(self, '_t0', time.time())) * 1000:.0f} ms"
            + (f"; offline: {', '.join(self.offline.values())}" if self.offline else "")
            + (f"; {self.m3u_summary}" if self.m3u_summary else "")
            + (f"; stacking: {self.stack_found['value']} ({self.stack_found['key']})" if self.stack_found else "; stacking setting not found on the DVR"))

    def load_ref(self, url):
        """A category playlist (e.g. a FastChannels feed): labels channels that have no group yet, by Gracenote ID, then name."""
        try:
            entries = parse_m3u(_http_get(url, 60))
        except Exception as e:
            self.ref_summary = ""
            self.ref_error = f"{type(e).__name__}: {e}"
            return False
        scope = lambda c: not c["hdhr"] and not c["m3uGroup"] and not c["m3uGenres"]
        by_st = self.apply_m3u([e for e in entries if e.get("station")], scope, True)[1]
        by_name = self.apply_m3u([dict(e, id="", tvgId="", number="", station="") for e in entries], scope)[1]
        self.ref_summary = f"Category playlist: labelled {by_st} channels by Gracenote ID, {by_name} by name"
        self.ref_error = None
        return True

    def import_m3u(self, entries):
        """Playlist file read in the page (Sources… → Advanced): groups for non-antenna channels."""
        return self.apply_m3u(entries, lambda c: not c["hdhr"])

    def load_guide(self, refresh=False):
        """Profile every channel from the DVR's Gracenote guide data (what it airs over the next 24h)."""
        with self.lock:
            if self.guide_loaded and not refresh:
                return self.guide_info
            try:
                if refresh:
                    _guide_cache["at"] = 0
                t0 = time.time()
                r = guide_profiles(self.dvr)
                profiles = r.get("profiles") or []
                log(f"Guide data: {len(profiles)} stations read in {(time.time() - t0) * 1000:.0f} ms"
                    + (f" ({'; '.join(map(str, r.get('notes') or []))[:300]})" if not profiles else ""))
            except Exception as e:
                profiles, r = [], {"notes": [str(e)]}
                log(f"Guide data couldn't be read: {type(e).__name__}: {e}")
            idx = {}
            for p in profiles:
                for k in p["keys"]:
                    kk = str(k).lower()
                    if kk and kk not in idx:
                        idx[kk] = p
            best = {}
            for c in self.ch.values():
                rr = c["raw"]
                c["guide"] = next((idx[_jstr(v).lower()] for v in (rr.get("Station"), rr.get("ID"), c["number"], c["callsign"], c["name"])
                                   if v is not None and v != "" and _jstr(v).lower() in idx), None)
                st = rr.get("Station")
                if st and c["guide"] and (st not in best or c["guide"]["total"] > best[st]["total"]):
                    best[st] = c["guide"]
            n = 0
            for c in self.ch.values():
                st = c["raw"].get("Station")
                if st and st in best:  # same Gracenote ID = same schedule: use the most complete listing
                    c["guide"] = best[st]
                n += bool(c["guide"])
            self.guide_loaded = True
            self.guide_info = {"available": bool(profiles), "withListings": n, "notes": r.get("notes") or []}
            return self.guide_info

    def channel_json(self, c):
        out = {k: v for k, v in c.items() if k not in ("stackOf",)}
        out["guideSummary"] = guide_summary(c.get("guide"))
        return out

    DERIVED = ("m3uGroup", "m3uGenres", "m3uDesc", "tvgId", "guide")

    def derived_json(self):
        """What changes when playlists or guide data are (re)read: per channel."""
        return {u: dict({k: c.get(k) for k in self.DERIVED}, guideSummary=guide_summary(c.get("guide"))) for u, c in self.ch.items()}

    def to_json(self):
        return {"devices": self.devices, "priorityRaw": self.priority_raw, "stackFound": self.stack_found,
                "offline": self.offline, "hiddenUids": sorted(self.hidden_uids), "hiddenKeys": sorted(self.hidden_keys),
                "m3uSummary": self.m3u_summary, "m3uMisses": getattr(self, "m3u_misses", []), "refSummary": self.ref_summary,
                "refError": getattr(self, "ref_error", None), "guideLoaded": self.guide_loaded, "guide": self.guide_info,
                "channels": [self.channel_json(c) for c in self.ch.values()]}


_snapshot = {"snap": None}
_snapshot_lock = threading.Lock()


def current_snapshot(dvr, reload=False):
    """The shared snapshot the page works from; rebuilt on request (page load, Reload channels)."""
    with _snapshot_lock:
        if reload or _snapshot["snap"] is None:
            s = Snapshot(dvr)
            s.load(read_layout())
            _snapshot["snap"] = s
        return _snapshot["snap"]



def better_key(c, prio):
    """Which copy of a channel is best: highest-priority source (the DVR's source order), then favorite, HD, lower number."""
    return (prio.get(c["deviceId"], 9999), -int(bool(c["favorite"])), -int(bool(c["hd"])), num_val(c["number"]))


def analyze_dups(ch, prio, L, stack_found=None):
    """Stacks and duplicate sets over the live channels.
    Stacks: copies on different sources that Channels merges into one guide entry ("Stack Duplicates"): by
    channel number (same number, not two different Gracenote stations) or by guide data (same Gracenote ID).
    The best copy represents the stack; the others follow it and are never offered as duplicates.
    Duplicates: union-find over shared keys (Gracenote station, tvg-id, normalized name), strongest first;
    two sets with different station IDs are never merged (two CBS affiliates are different channels).
    Returns {"stackOf": {uid: rep}, "stackN": {uid: n}, "sets": [{"uids": [best first...], "keeper": uid}]}."""
    L = L or {}
    excl, dyn = set(L.get("excludedSources") or []), L.get("dynamicSources") or {}
    mode = L.get("stackBy") or stack_found or "number"
    live = [c for c in ch.values() if c["deviceId"] not in excl and c["deviceId"] not in dyn]
    bk = lambda c: better_key(c, prio)
    stack_of, stack_n, groups = {}, {}, {}
    for c in live:
        st = _jstr(c["raw"].get("Station")) if c["raw"].get("Station") else ""
        key = ("g:" + st if st else None) if mode == "guide" else ("n:" + _jstr(c["number"]) if _jstr(c["number"]) else None)
        if key:
            groups.setdefault(key, []).append(c)
    for lst in groups.values():
        if len({c["deviceId"] for c in lst}) < 2:
            continue
        if mode == "number" and len({c["raw"].get("Station") for c in lst if c["raw"].get("Station")}) > 1:
            continue  # same number, different stations
        lst.sort(key=bk)
        for c in lst:
            stack_n[c["uid"]] = len(lst)
            if c is not lst[0]:
                stack_of[c["uid"]] = lst[0]["uid"]
    not_dup = set(L.get("notDup") or [])
    live = [c for c in live if c["uid"] not in not_dup and c["uid"] not in stack_of]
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
            return False  # conflicting station IDs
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
    for prefix in ("st:", "tv:", "nm:"):  # strongest evidence first, so station matches form before names bridge them
        for c in live:
            for k in keys(c):
                if not k.startswith(prefix):
                    continue
                prev = by_key.setdefault(k, [])
                # no station ID, and the name matches several different stations: ambiguous, don't guess
                distinct = {",".join(sorted(stations[find(o)])) for o in prev} - {""}
                if prefix != "st:" and not c["raw"].get("Station") and len(distinct) > 1:
                    prev.append(c["uid"]); continue
                for o in prev:
                    if union(c["uid"], o):
                        break  # join the first compatible match only
                prev.append(c["uid"])
    sets = {}
    for c in live:
        sets.setdefault(find(c["uid"]), []).append(c)
    keep = set(L.get("dupKeep") or [])
    out = []
    for lst in sets.values():
        if len({c["deviceId"] for c in lst}) < 2:
            continue  # only across different sources
        lst.sort(key=bk)
        uids = [c["uid"] for c in lst]
        out.append({"uids": uids, "keeper": next((u for u in uids if u in keep), uids[0])})
    return {"stackOf": stack_of, "stackN": stack_n, "sets": out}


DEFAULT_GROUPS = ["Locals", "News", "Sports", "Entertainment", "Movies", "Kids & Family", "Documentary & Learning",
                  "Lifestyle", "Classic TV", "Music", "Spanish", "Religious"]


def new_layout():
    groups = [{"id": _new_id(), "name": TYPE_DEFAULT_NAMES.get(n, n), "color": PALETTE[i % len(PALETTE)]} for i, n in enumerate(DEFAULT_GROUPS)]
    return {"groups": groups, "members": {}, "collection": None, "includeUnsorted": True,
            "typeGroups": {n: groups[i]["id"] for i, n in enumerate(DEFAULT_GROUPS)}}


def coll_name(c):
    return c.get("name") or c.get("title") or c.get("slug")


class Lineup:
    """Your groups (the layout) applied to the DVR's channels (a Snapshot). Everything that changes the layout by
    rule lives here, used by both the page (through /local/engine/...) and the scheduled update:
    new and missing channels, event sources, filing, duplicates, sorting, and what gets saved where.
    Channels in self.ch include missing ones (in the layout but not on the DVR), shaped like the page's."""

    def __init__(self, snap, L=None):
        self.snap, self.dvr = snap, snap.dvr
        self.L = L if L and L.get("groups") else new_layout()
        self.L.setdefault("members", {})
        for c in (self.L.get("dynamicSources") or {}).values():  # older layouts kept this on the source
            g = next((g for g in self.L["groups"] if g["id"] == c.get("group")), None)
            if g and not g.get("saveTo"):
                g["saveTo"] = "main" if c.get("saveTo") == "main" else "own"
                if c.get("collSlug"):
                    g["collSlug"], g["collName"] = c["collSlug"], c.get("collName")
            for k in ("saveTo", "collSlug", "collName"):
                c.pop(k, None)
        self.devices, self.prio, self.hidden_uids = snap.devices, snap.prio, snap.hidden_uids
        seed_layout_rules(self.L)
        self.stack_found = (snap.stack_found or {}).get("value")
        self.ch = dict(snap.ch)
        self.rules = Rules(self.L, self.devices)
        self.rules.vague = self.vague_groups()
        self.missing = {}
        self.key_override = {}
        self.collections = None
        self.log = {"new": [], "gone": [], "removed": [], "saved": [], "skipped": [], "notes": []}
        self.notices = {}

    def add_missing(self, uid, k, reason):
        dev = uid[:uid.index("|")]
        d = next((d for d in self.devices if d["DeviceID"] == dev), None)
        c = {"uid": uid, "key": _jstr(k.get("key") if k.get("key") is not None else uid[uid.index("|") + 1:]), "altKeys": [],
             "number": _jstr(k.get("number")), "name": k.get("name") or uid[uid.index("|") + 1:], "callsign": "", "logo": k.get("logo") or "",
             "hidden": False, "categories": [], "source": (d.get("FriendlyName") or dev) if d else (k.get("source") or dev),
             "deviceId": dev, "hdhr": bool(k.get("hdhr")), "raw": {}, "m3uGroup": "", "m3uGenres": "", "missing": True, "reason": reason,
             "favorite": False, "hd": False}
        self.ch[uid] = self.missing[uid] = c

    def reconcile(self):
        """New channels → Unsorted (flagged), vanished ones stay in place marked missing (ended event-source
        channels are forgotten), the snapshot of known channels is updated."""
        L, sn = self.L, self.snap
        first_run = not isinstance(L.get("known"), list)
        known = set(L.get("known") or [])
        info = L.get("knownInfo") or {}
        offline = sn.offline
        self.offline_kept, self.removed = 0, []
        dropped = L.setdefault("droppedKeys", [])
        for u in L.get("known") or []:
            if u in self.ch or u in self.hidden_uids:
                continue
            dev = u[:u.index("|")] if "|" in u else u
            if self.dyn_cfg(dev) and dev not in offline:  # ended event: forget it, ignore its key if still in a collection
                k = info.get(u, {}).get("key")
                if k is not None and _jstr(k) not in dropped:
                    dropped.append(_jstr(k))
                self.log["gone"].append({"uid": u, "name": info.get(u, {}).get("name", u), "source": info.get(u, {}).get("source", "")})
                continue
            was_missing = bool(info.get(u, {}).get("missing"))
            self.add_missing(u, info.get(u) or {}, "source didn't load" if dev in offline else (info.get(u, {}).get("reason") or "no longer on the DVR"))
            if dev in offline:
                self.offline_kept += 1
            elif not was_missing:
                self.removed.append(u)
        L["pendingNew"] = [u for u in (L.get("pendingNew") or []) if u in self.ch and not self.dyn_cfg(u.split("|")[0])]
        seen, all_g = set(), [UNSORTED, EXCLUDED] + [g["id"] for g in L["groups"]]
        for gid in list(L["members"]):
            if gid not in all_g:
                del L["members"][gid]
        for gid in all_g:
            out = []
            for u in L["members"].get(gid) or []:
                if u in self.ch and u not in seen:
                    seen.add(u); out.append(u)
            L["members"][gid] = out
        self.just_arrived = []
        for u, c in self.ch.items():
            if u not in seen:
                L["members"][UNSORTED].append(u)
                if not first_run and u not in known and not self.dyn_cfg(c["deviceId"]):
                    self.just_arrived.append(u)
        live_keys = {_jstr(c["key"]) for c in self.ch.values() if not c.get("missing")}
        L["droppedKeys"] = [k for k in dropped if k not in live_keys][-1000:]
        self.enforce_dynamic()
        for u in self.just_arrived:
            if u not in L["pendingNew"]:
                L["pendingNew"].append(u)
        self.removed_names = [info.get(u, {}).get("name") or (L.get("knownNames") or {}).get(u) or u.split("|")[-1] for u in self.removed]
        for u, nm in zip(self.removed, self.removed_names):
            self.log["removed"].append({"uid": u, "name": nm, "source": info.get(u, {}).get("source", "")})
        self.snapshot_known()
        L.pop("knownNames", None)
        self.sort_list(UNSORTED, "number")

    def snapshot_known(self):
        self.L["known"] = list(self.ch)
        self.L["knownInfo"] = {u: dict({"name": c["name"], "number": c["number"], "key": c["key"], "hdhr": c["hdhr"], "logo": c["logo"],
                                        "source": c["source"]}, **({"missing": True, "reason": c["reason"]} if c.get("missing") else {}))
                               for u, c in self.ch.items()}

    def vague_groups(self):
        """Playlist group titles shared by every channel of a source (5 or more): a label like "HD", not a category."""
        by_dev = {}
        for c in self.ch.values():
            if not c.get("missing"):
                by_dev.setdefault(c["deviceId"], []).append(c.get("m3uGroup") or "")
        return {(d, gs[0]) for d, gs in by_dev.items() if len(gs) >= 5 and gs[0] and all(g == gs[0] for g in gs)}

    def enforce_dynamic(self):
        """Each dynamic (event) source: its group exists, its channels are in it, sorted."""
        L = self.L
        for dev, cfg in (L.get("dynamicSources") or {}).items():
            g = next((g for g in L["groups"] if g["id"] == cfg.get("group")), None)
            if not g:
                g = self.ensure_group(cfg.get("groupName") or next((d.get("FriendlyName") or dev for d in self.devices if d["DeviceID"] == dev), dev))
                cfg["group"] = g["id"]
            cfg["groupName"] = g["name"]
            target, excl = self.members(g["id"]), set(self.members(EXCLUDED))
            mine = [u for u, c in self.ch.items() if c["deviceId"] == dev and not c.get("hidden")]
            elsewhere = [u for u in mine if u not in target and u not in excl]
            if elsewhere:
                self.move(elsewhere, g["id"])
            self.sort_list(g["id"], cfg.get("sort") or "number")

    def load_collections(self):
        if self.collections is None:
            c = self.get("/dvr/collections/channels")
            self.collections = c if isinstance(c, list) else []
        return self.collections

    def main_collection(self):
        L, colls = self.L, self.load_collections()
        main = next((c for c in colls if c.get("slug") == L.get("collection")), None)
        if not main and L.get("collectionName"):
            same = [c for c in colls if coll_name(c) == L["collectionName"]]
            main = same[0] if len(same) == 1 else None
        return main

    def match_collection(self):
        """Match the main collection's items back to channels, remembering the exact item string each one uses
        (so saving keeps the DVR's identifiers). Items not on the DVR are kept, as missing channels."""
        main = self.main_collection()
        by_key, by_alt = {}, {}
        for u, c in self.ch.items():
            by_key.setdefault(_jstr(c["key"]), u)
            for a in c.get("altKeys") or []:
                by_alt.setdefault(a, u)
        self.key_override, rank, added = {}, {}, False
        dropped, hidden_keys = set(self.L.get("droppedKeys") or []), self.snap.hidden_keys
        for i, k in enumerate((main or {}).get("items") or []):
            k = _jstr(k)
            u = by_key.get(k) or by_alt.get(k)
            if not u and (k in dropped or k in hidden_keys):
                continue  # an ended event (next save drops it) / hidden on the DVR
            if not u:
                u = f"missing|{k}"
                if u not in self.ch:
                    self.add_missing(u, {"key": k, "name": k, "source": "unknown source"}, "in this collection but not on the DVR")
                    added = True
                by_key[k] = u
            if u not in rank:
                rank[u], self.key_override[u] = i, k
        if added:
            placed = {u for l in self.L["members"].values() for u in l}
            for u in self.ch:
                if u.startswith("missing|") and u not in placed:
                    self.members(UNSORTED).append(u)
            self.snapshot_known()
        return rank

    def reconcile_managed(self):
        """Separate collections: relink renamed ones, flag deleted ones (never recreated silently)."""
        colls, flagged = self.load_collections(), []
        for g in self.L["groups"]:
            if not g.get("collSlug") or g.get("collState") == "deleted":
                continue
            same = next((c for c in colls if c.get("slug") == g["collSlug"]), None)
            if same:
                g["collName"] = coll_name(same); continue
            by_name = [c for c in colls if coll_name(c) == g.get("collName")]
            if len(by_name) == 1:
                g["collSlug"] = by_name[0]["slug"]; continue
            g["collState"] = "deleted"; flagged.append(g.get("collName") or g["name"])
        if flagged:
            self.notices["deleted"] = flagged
        return flagged

    def attach(self):
        """Bring back the missing channels the layout knows about, without changing anything (for page operations)."""
        info = self.L.get("knownInfo") or {}
        for u in self.L.get("known") or []:
            if u not in self.ch and u not in self.hidden_uids and "|" in u:
                self.add_missing(u, info.get(u) or {}, info.get(u, {}).get("reason") or "no longer on the DVR")
        return self

    def open(self):
        """What the page does on load, minus filing (which waits for guide data): see file_new."""
        self.reconcile()
        self.reconcile_managed()
        self.match_collection()
        return self

    # --- where the rules put a channel
    def guess(self, c, as_is=False):
        return self.rules.guess(c, as_is)

    def target_gid(self, t):
        """The group a rule's target is (None if it names a group that doesn't exist yet)."""
        if "gid" in t:
            return t["gid"] if any(g["id"] == t["gid"] for g in self.L["groups"]) else None
        want = t["name"].lower()
        return next((g["id"] for g in self.L["groups"] if g["name"].lower() == want), None)

    def target_label(self, t):
        gid = self.target_gid(t)
        return self.group_label(gid) if gid else f"{t.get('name', '?')} (new group)"

    def target_group(self, t):
        gid = self.target_gid(t)
        return next(g for g in self.L["groups"] if g["id"] == gid) if gid else self.ensure_group(t["name"])

    def guesses_json(self, as_is=False):
        out = {}
        for u, c in self.snap.ch.items():
            r = self.guess(c, as_is)
            if r:
                out[u] = {"to": self.target_gid(r[0]), "label": self.target_label(r[0]), "why": r[1]}
        return out

    def guide_json(self):
        out = {}
        for u, c in self.snap.ch.items():
            gt = self.rules.guide_type(c)
            if gt:
                out[u] = {"type": self.group_label(gt["gid"]), "share": gt["share"]}
        return out

    def file_new(self, uids, auto=None):
        """File channels that just arrived (still in Unsorted) by the rules, then set lower-priority copies aside."""
        L = self.L
        auto = L.get("autoNew") is not False if auto is None else auto
        arrived = [u for u in uids if u in self.members(UNSORTED)]
        for u in arrived:
            c = self.ch[u]
            self.log["new"].append({"uid": u, "name": c["name"], "source": c["source"], "group": "Unsorted", "why": ""})
        placed = 0
        if not auto or not arrived:
            return placed
        todo = [u for u in arrived if not self.src_off(self.ch[u]) and not self.dyn_cfg(self.ch[u]["deviceId"])]
        if todo and not all(self.ch[u]["m3uGroup"] or self.ch[u]["m3uGenres"] for u in todo):
            self.snap.load_guide()  # some have no playlist category: guide data helps
        for u in todo:
            c = self.ch[u]
            r = self.guess(c)
            if not r:
                continue
            g = self.target_group(r[0])
            self.insert_by_number(u, g["id"])
            placed += 1
            for x in self.log["new"]:
                if x["uid"] == u:
                    x.update(group=g["name"], why=r[1])
        self.file_lower_copies(arrived)
        return placed

    def insert_by_number(self, uid, gid):
        """Move into a group; if the group is in channel-number order, at its place in that order."""
        l = self.members(gid)
        nv = self.__dict__.setdefault("_nv", {})  # channel numbers as numbers, worked out once per operation
        num = lambda x: nv[x] if x in nv else nv.setdefault(x, num_val(self.number_of(x)))
        nums = [num(x) for x in l]
        before = None
        if all(nums[i - 1] <= nums[i] for i in range(1, len(nums))):
            mine = num(uid)
            before = next((x for x, v in zip(l, nums) if v > mine), None)
        self.move([uid], gid, before)

    # --- editing rules
    def set_group_rules(self, gid, rules, settings=None):
        """Replace one group's rules (from the Rules… editor)."""
        others = [r for r in self.L.get("rules") or [] if r.get("group") != gid]
        mine = []
        for r in rules or []:
            r = {k: v for k, v in r.items() if not k.startswith("_") and k != "newerDefault"}
            if r.get("kind") not in RULE_KINDS:
                continue
            r["group"] = gid
            r.setdefault("id", _new_id())
            s = SEED_BY_KEY.get(r.get("default") or "")
            if s:
                r["edited"] = [r.get("mode"), list(r.get("terms") or []), r.get("antenna", True), r.get("outright", False)] != \
                    [s["mode"], s["terms"], s.get("antenna", True), s.get("outright", False)]
            mine.append(r)
        self.L["rules"] = others + mine
        for k in ("antennaGroup", "playlistGroups"):
            if settings and k in settings:
                self.L[k] = settings[k]
        seed_layout_rules(self.L)
        self.rules = Rules(self.L, self.devices)
        self.rules.vague = self.vague_groups()

    def rule_moves(self, old):
        """Channels whose destination changed because the rules changed, as suggestions (same shape as propose)."""
        self.mark_dups()
        key = lambda r: json.dumps(r[0], sort_keys=True) if r else None
        out = []
        for gid in [UNSORTED] + [g["id"] for g in self.L["groups"]]:
            for u in list(self.L["members"].get(gid) or []):
                c = self.snap.ch.get(u)
                if not c or self.dyn_cfg(c["deviceId"]) or self.src_off(c) or c.get("stackOf"):
                    continue
                lst = self.dup_set.get(u)
                if lst and self.keeper_of(lst) is not c:
                    continue  # a lower copy of a duplicate stays where it is
                before, now = old.guess(c), self.rules.guess(c)
                if not now or key(before) == key(now):
                    continue
                to = self.target_gid(now[0])
                if to == gid:
                    continue
                out.append({"uid": u, "from": gid, "key": to or "new:" + now[0]["name"], "to": self.target_label(now[0]),
                            "why": now[1], "do": {"target": now[0]}})
        return out

    def rule_matches(self, gid):
        return [c["name"] for c in self.snap.ch.values() if (r := self.guess(c)) and self.target_gid(r[0]) == gid]

    # --- duplicates: which copy stays
    def keeper_of(self, lst):
        keep = set(self.L.get("dupKeep") or [])
        return next((c for c in lst if c["uid"] in keep), lst[0])

    def locate(self, uid):
        for g, l in self.L["members"].items():
            if uid in l:
                return g, l.index(uid)
        return UNSORTED, -1

    def apply_dup_set(self, lst, keeper):
        """Keep one copy in the lineup and move the others to Excluded; the keeper takes the best existing spot."""
        moved_map = self.L.setdefault("dupMoved", {})
        in_lineup = lambda c: self.locate(c["uid"])[0] != EXCLUDED
        others = [c for c in lst if c is not keeper]
        if not in_lineup(keeper):
            spot = next((c for c in others if in_lineup(c)), None)
            if spot:
                for l in self.L["members"].values():
                    if keeper["uid"] in l:
                        l.remove(keeper["uid"])
                g, i = self.locate(spot["uid"])
                self.L["members"][g].insert(i, keeper["uid"])
        moved_map.pop(keeper["uid"], None)
        moved = [c for c in others if in_lineup(c)]
        if moved:
            self.move([c["uid"] for c in moved], EXCLUDED)
        for c in others:
            if self.locate(c["uid"])[0] == EXCLUDED:
                moved_map[c["uid"]] = keeper["uid"]
        return len(moved)

    def keep_copy(self, uid):
        """Keep this copy of a duplicated channel (dup dialog → Keep this one)."""
        self.mark_dups()
        lst = self.dup_set.get(uid)
        if not lst:
            return 0
        self.L["dupKeep"] = [u for u in (self.L.get("dupKeep") or []) if u not in {c["uid"] for c in lst}] + [uid]
        return self.apply_dup_set(lst, self.ch[uid])

    # --- proposals: the rules suggest, you confirm (layout.declined[uid] = the suggestion you unticked)
    def group_label(self, gid):
        return {EXCLUDED: "Excluded", UNSORTED: "Unsorted"}.get(gid) or next((g["name"] for g in self.L["groups"] if g["id"] == gid), "?")

    def propose(self, uids, as_is=False):
        """Where the rules would put each of these channels, if that's somewhere else."""
        self.mark_dups()
        out = []
        for u in uids:
            c = self.ch.get(u)
            if not c or c.get("missing") or self.dyn_cfg(c["deviceId"]) or self.src_off(c) or c.get("stackOf"):
                continue
            frm, lst = self.group_of(u), self.dup_set.get(u)
            if lst:
                k = self.keeper_of(lst)
                if k is not c and frm != EXCLUDED:
                    out.append({"uid": u, "from": frm, "key": EXCLUDED, "to": "Excluded", "why": f"duplicate of {k['source']}'s copy (higher priority)",
                                "do": {"exclude": k["uid"]}})
                    continue
                if k is not c:
                    continue
            r = self.guess(c, as_is)
            if not r:
                continue
            gid = self.target_gid(r[0])
            if gid == frm:
                continue
            out.append({"uid": u, "from": frm, "key": gid or "new:" + r[0]["name"], "to": self.target_label(r[0]), "why": r[1], "do": {"target": r[0]}})
        return out

    def propose_dups(self):
        """Resolve duplicates: keep the copy from the highest-priority source, exclude the others."""
        self.mark_dups()
        out, seen = [], set()
        for lst in self.dup_set.values():
            if id(lst) in seen:
                continue
            seen.add(id(lst))
            k = self.keeper_of(lst)
            for c in lst:
                if c is not k and self.group_of(c["uid"]) != EXCLUDED:
                    why = f"keep {k['source']}'s copy ({k['number']}) instead" + (", which takes this one's place" if self.group_of(k["uid"]) == EXCLUDED else "")
                    out.append({"uid": c["uid"], "from": self.group_of(c["uid"]), "key": EXCLUDED, "to": "Excluded", "why": why,
                                "do": {"dupset": [x["uid"] for x in lst], "keeper": k["uid"]}})
        return out

    def apply(self, ticked, unticked):
        """Apply the suggestions left ticked; remember the unticked ones so they come back unticked."""
        dec = self.L.setdefault("declined", {})
        for it in ticked:
            u, do = it["uid"], it.get("do") or {}
            if u not in self.ch:
                continue
            if "target" in do:
                self.insert_by_number(u, self.target_group(do["target"])["id"])
            elif "exclude" in do:
                self.move([u], EXCLUDED)
                self.L.setdefault("dupMoved", {})[u] = do["exclude"]
            elif "dupset" in do:
                lst = [self.ch[x] for x in do["dupset"] if x in self.ch]
                k = self.ch.get(do["keeper"])
                if k and lst:
                    self.apply_dup_set(lst, k)
                    self.L["dupKeep"] = [x for x in (self.L.get("dupKeep") or []) if x not in do["dupset"]] + [k["uid"]]
            dec.pop(u, None)
        for it in unticked:
            dec[it["uid"]] = it["key"]
        return len(ticked)

    def file_selected(self, uids):
        """“File these for me”: run the rules on just these channels (an explicit action, so no preview)."""
        moved, none = [], []
        for u in uids:
            c = self.ch.get(u)
            if not c or c.get("missing") or self.dyn_cfg(c["deviceId"]):
                continue
            r = self.guess(c)
            if not r:
                none.append(c["name"]); continue
            g = self.target_group(r[0])
            if self.group_of(u) == g["id"]:
                continue
            self.insert_by_number(u, g["id"])
            moved.append(f"{c['name']} → {g['name']}")
        self.file_lower_copies(uids)
        return moved, none

    # --- saving
    def items_of(self, gids):
        """The collection items for these groups, in order: each channel once (by the string the collection
        already uses for it), sources you excluded left out. Also returns the uids per group (for Preview)."""
        items, used, sections = [], set(), []
        excl = set(self.L.get("excludedSources") or [])
        for gid in gids:
            rows = []
            for uid in self.L["members"].get(gid, []):
                if uid.split("|")[0] in excl:
                    continue
                key = self.key_override.get(uid) or self.key_of(uid)[0]
                if key in used:
                    continue
                used.add(key); items.append(key); rows.append(uid)
            sections.append({"gid": gid, "uids": rows})
        return items, sections

    def plan(self):
        """What a save writes: the main collection, then each group saved separately.
        [{main, gid, slug, name, items, create, adopt, edited}] plus the main collection's sections."""
        L, colls = self.L, self.load_collections()
        main = self.main_collection()
        self.match_collection()
        gids = [g["id"] for g in L["groups"] if (g.get("saveTo") or "main") != "own"]
        if L.get("includeUnsorted") is not False:
            gids.append(UNSORTED)
        items, sections = self.items_of(gids)
        plan = [{"main": True, "gid": None, "slug": (main or {}).get("slug"), "name": coll_name(main) if main else "the main collection", "items": items}]
        for g in L["groups"]:
            if (g.get("saveTo") or "main") == "main" or g.get("collState") == "deleted":
                continue
            coll = next((c for c in colls if c.get("slug") == g.get("collSlug")), None)
            adopt = False
            if not coll:  # first save: reuse an existing collection with the group's name rather than making a second
                same = [c for c in colls if coll_name(c) == (g.get("collName") or g["name"]) and c.get("slug") != (main or {}).get("slug")]
                if len(same) == 1:
                    coll, adopt = same[0], True
            if coll and main and coll.get("slug") == main.get("slug"):
                continue  # same as the main collection: main wins
            plan.append({"main": False, "gid": g["id"], "slug": (coll or {}).get("slug"), "name": coll_name(coll) if coll else (g.get("collName") or g["name"]),
                         "items": self.items_of([g["id"]])[0], "create": not coll, "adopt": adopt})
        last = L.get("lastSaved") or {}
        for p in plan:
            cur = next((c for c in colls if c.get("slug") == p["slug"]), None)
            p["current"] = [_jstr(x) for x in (cur or {}).get("items") or []] if cur else None
            p["edited"] = bool(cur and p["slug"] in last and p["current"] != last[p["slug"]])
        return plan, sections

    def write(self, p):
        """Write one plan entry to the DVR: create or adopt the collection if needed, replace only its items."""
        slug = p["slug"]
        g = next((g for g in self.L["groups"] if g["id"] == p.get("gid")), None)
        if p.get("create"):
            req = urllib.request.Request(self.dvr + "/dvr/collections/channels/new", data=json.dumps({"name": p["name"]}).encode(),
                                         method="POST", headers={"Content-Type": "application/json"})
            with _urlopen(req, 30) as r:
                slug = json.loads(r.read() or b"{}").get("slug")
        if g is not None and (p.get("create") or p.get("adopt")):
            g["collSlug"], g["collName"] = slug, p["name"]
            g.pop("collState", None)
        try:
            fresh = self.get(f"/dvr/collections/channels/{urllib.parse.quote(slug)}") or {}
        except Exception:
            fresh = next((c for c in self.load_collections() if c.get("slug") == slug), {})
        before = [_jstr(x) for x in fresh.get("items") or []]
        if before and before != [_jstr(x) for x in p["items"]]:
            backup_collection(slug, p["name"], before)  # Collections… → Versions can put it back
        self.put(f"/dvr/collections/channels/{urllib.parse.quote(slug)}", dict(fresh, items=p["items"]))
        self.L.setdefault("lastSaved", {})[slug] = [_jstr(x) for x in p["items"]]
        log(f"Saved collection “{p['name']}”: {len(p['items'])} channels{' (created)' if p.get('create') else ''}")
        return slug

    def page_json(self):
        """What the page needs after a layout operation."""
        return {"layout": self.L, "missing": list(self.missing.values()), "keyOverride": self.key_override,
                "guesses": self.guesses_json(), "guessesAsIs": self.guesses_json(as_is=True), "guideTypes": self.guide_json()}

    def commit(self, rev0=None):
        """Write the layout, unless the page or an update changed it since it was read (rev0)."""
        with _layout_lock:
            if rev0 is not None and ((read_layout() or {}).get("rev") or 0) != rev0:
                return False
            write_layout(self.L)
            return True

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

    # --- duplicates and stacks
    def better_key(self, c):
        return better_key(c, self.prio)

    def mark_dups(self):
        r = analyze_dups(self.snap.ch, self.prio, self.L, self.stack_found)
        for c in self.ch.values():
            c["stackOf"] = r["stackOf"].get(c["uid"])
        self.dup_set = {u: [self.ch[x] for x in st["uids"]] for st in r["sets"] for u in st["uids"]}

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

    # --- the run
    def save_collections(self):
        """The scheduled update's save: the same plan as Save in the app, written only where that's safe."""
        L = self.L
        if L.get("unsaved"):
            self.log["skipped"].append("you have unsaved changes in the app, so nothing was saved to the DVR (Save there when you're ready)")
            return
        if not self.main_collection():
            self.log["skipped"].append("no collection is chosen in the app yet" if not L.get("collection")
                                       else "the collection you save to isn't on the DVR any more; open the app to pick one")
        plan, _ = self.plan()
        last = L.get("lastSaved") or {}
        for p in plan:
            if p["main"] and not p["slug"]:
                continue
            if p.get("create") or p.get("adopt"):
                self.log["skipped"].append(f"“{p['name']}” has no collection on the DVR yet (Save once in the app)")
                continue
            if p["slug"] not in last:
                self.log["skipped"].append(f"“{p['name']}” hasn't been saved from the app yet")
                continue
            if p["edited"]:
                self.log["skipped"].append(f"“{p['name']}” was changed in Channels since the app last saved it, so it wasn't overwritten")
                continue
            if p["items"] == p["current"]:
                continue
            cur = p["current"] or []
            self.write(p)
            self.log["saved"].append({"name": p["name"], "items": len(p["items"]), "added": len(set(p["items"]) - set(cur)), "removed": len(set(cur) - set(p["items"]))})

    def summary(self):
        lg, parts = self.log, []
        lin = [x for x in lg["new"] if x.get("why") != "event source"]
        ev = [x for x in lg["new"] if x.get("why") == "event source"]
        if lin:
            parts.append(f"{len(lin)} new channel{'s' if len(lin) != 1 else ''}")
        if lg.get("removed"):
            parts.append(f"{len(lg['removed'])} no longer on the DVR (marked missing)")
        if ev or lg["gone"]:
            parts.append(f"events: {len(ev)} added, {len(lg['gone'])} ended")
        if lg["saved"]:
            parts.append("saved " + ", ".join(f"“{s['name']}”" for s in lg["saved"]))
        if lg["skipped"]:
            parts.append(f"{len(lg['skipped'])} not saved")
        return "; ".join(parts) if parts else "No changes"

    def result(self, status, summary):
        return {"status": status, "summary": summary, **self.log}



class Updater:
    """One scheduled (or Update Now) run."""

    def __init__(self, dvr):
        self.dvr = dvr
        self.log = {"new": [], "gone": [], "removed": [], "saved": [], "skipped": [], "notes": []}

    def run(self):
        """The scheduled update: the page's load path (reconcile, filing new channels), then save."""
        L0 = read_layout()
        if not L0 or not L0.get("groups") or not isinstance(L0.get("known"), list):
            return self.result("skipped", "Open the app once first, so it can take a snapshot of your channels.")
        rev0 = L0.get("rev") or 0
        before = json.dumps(L0, sort_keys=True)
        sn = Snapshot(self.dvr)
        sn.load(L0)
        excluded = set(L0.get("excludedSources") or [])
        offline = [n for d, n in sn.offline.items() if d not in excluded]
        if offline:
            return self.result("skipped", f"Couldn't load channels from {', '.join(offline)}; will try again next time.")
        lu = Lineup(sn, L0)
        lu.log = self.log
        lu.open()
        lu.file_new(lu.just_arrived)
        for g in lu.notices.get("deleted") or []:
            self.log["skipped"].append(f"“{g}” was deleted in Channels, so it isn't saved any more (the app flags the group)")
        with _layout_lock:
            if ((read_layout() or {}).get("rev") or 0) != rev0:
                return self.result("skipped", "Your layout changed while updating; will try again next time.")
            lu.save_collections()
            if json.dumps(lu.L, sort_keys=True) != before:
                lu.L["lastAuto"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                write_layout(lu.L)
        return self.result("ok", self.summary())

    def summary(self):
        return Lineup.summary(self)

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
        every = env("UPDATE_EVERY")
        try:
            self.env_every = parse_every(every) if every is not None else None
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
        return {"every": every, "everyFrom": src, "next": self.next_at() if self.dvr else None, "running": self.running,
                "history": (st.get("history") or [])[:20], "now": time.time(), "rev": lay.get("rev") or 0}

    def run(self, trigger):
        if not self.dvr:
            return {"status": "skipped", "summary": "No Channels DVR set yet.", "trigger": trigger}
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
            if n and self.dvr and time.time() >= n:  # nothing to do until a DVR is set
                self.run("schedule")

    def start(self):
        threading.Thread(target=self.loop, daemon=True, name="lineup-scheduler").start()
