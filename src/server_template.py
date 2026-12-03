#!/usr/bin/env python3
"""
Channels Lineup
---------------
Group and order your Channels DVR channels (News, Sports, Movies, ...) and keep
channel collections such as "All Channels" in that order, including new channels
that show up later.

Usage:
    python3 channels_lineup.py [DVR_ADDRESS] [--port 8189]

    DVR_ADDRESS  e.g. 192.168.1.50:8089 or http://dvr.local:8089. Optional: without it (or
                 CHANNELS_DVR), the page asks for the address the first time you open it.

Then open http://localhost:8189. Only the Python 3 standard library is needed.
See README.md for Docker, settings and how the scheduled update works.
"""
import argparse
import hashlib
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import xml.etree.ElementTree as ET
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
def env(name):
    """A setting from the environment. Earlier versions used LINEUP_ / SORTER_ prefixes; those still work."""
    for n in (name, "LINEUP_" + name, "SORTER_" + name):
        if os.environ.get(n):
            return os.environ[n]
    return None


# Where your groups and settings are kept (DATA_DIR; /data, a volume, in Docker)
DATA_DIR = env("DATA_DIR") or HERE
os.makedirs(DATA_DIR, exist_ok=True)
LAYOUT_FILE = os.path.join(DATA_DIR, "channels_layout.json")
PROXY_PREFIXES = ("/devices", "/dvr/collections/channels")

APP_VERSION = "0.1.0"  # also the release tag (v0.1.0); CI checks they match
PAGE = r"""__PAGE__"""
# docs/USER_GUIDE.md, shown in the app's Help panel (built in by build.py so the two always match)
GUIDE = r"""__GUIDE__"""

# ---------------------------------------------------------------- M3U support
ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')


def parse_m3u(text):
    """Return [{name, attrs}] for every #EXTINF entry."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line.upper().startswith("#EXTINF"):
            continue
        attrs = {k.lower(): v for k, v in ATTR_RE.findall(line)}
        rest = ATTR_RE.sub("", line)
        name = rest.split(",", 1)[1].strip() if "," in rest else ""
        out.append({
            "name": name or attrs.get("tvg-name", ""),
            "id": attrs.get("channel-id") or attrs.get("tvg-id") or "",
            "tvgId": attrs.get("tvg-id", ""),
            "number": attrs.get("channel-number") or attrs.get("tvg-chno") or "",
            "tvgName": attrs.get("tvg-name", ""),
            "station": attrs.get("tvc-guide-stationid", ""),
            "description": attrs.get("tvg-description") or attrs.get("tvc-guide-description") or "",
            "group": attrs.get("group-title", ""),
            "genres": ",".join(filter(None, [attrs.get("tvc-guide-genres", ""), attrs.get("tvc-guide-categories", ""),
                                             attrs.get("tvc-guide-tags", "")])),
        })
    return out


def _walk_strings(obj, key=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, k)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_strings(v, key)
    elif isinstance(obj, str):
        yield key, obj


_ssl_ctx = None


def ssl_context():
    """A verifying SSL context that also works with python.org builds on macOS.

    Those builds ship without a certificate list until "Install Certificates.command" is run,
    so https requests fail with CERTIFICATE_VERIFY_FAILED. If Python's own store can't verify
    anything, load the trusted roots macOS itself uses (via the `security` tool). Verification
    stays on either way.
    """
    global _ssl_ctx
    if _ssl_ctx is not None:
        return _ssl_ctx
    import ssl
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and sys.platform == "darwin":
        try:
            import subprocess
            pem = ""
            for kc in ("/System/Library/Keychains/SystemRootCertificates.keychain", "/Library/Keychains/System.keychain"):
                r = subprocess.run(["security", "find-certificate", "-a", "-p", kc], capture_output=True, text=True, timeout=20)
                pem += r.stdout
            if "BEGIN CERTIFICATE" in pem:
                ctx = ssl.create_default_context(cadata=pem)
        except Exception:
            pass
    if not ctx.get_ca_certs():
        try:
            import certifi  # if installed
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            pass
    _ssl_ctx = ctx
    return ctx


class DvrNotSetUp(Exception):
    pass


def _urlopen(req, timeout):
    if isinstance(req, str):
        req = urllib.request.Request(req)
    if req.full_url.startswith("https:"):
        r = urllib.request.urlopen(req, timeout=timeout, context=ssl_context())
    else:
        r = urllib.request.urlopen(req, timeout=timeout)
    # a Channels DVR that hasn't been signed in to yet sends every API call to its welcome page
    if urllib.parse.urlsplit(r.geturl()).path.rstrip("/").endswith("/welcome") and "/welcome" not in req.full_url:
        r.close()
        base = req.full_url.split("/", 3)
        raise DvrNotSetUp(f"the Channels DVR at {'/'.join(base[:3])} isn't set up yet: open it in a browser and sign in to your Channels account first")
    return r


def _http_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "ChannelsLineup/1.0", "Accept": "*/*"})
    with _urlopen(req, timeout) as r:
        return r.read().decode("utf-8", "replace")


def m3u_for_device(dvr, device_id):
    """Find the playlist behind an M3U source and parse it.

    Tries, in order: the source's saved config on the DVR (pasted text or URL),
    then the DVR's own M3U export of that source. Returns (entries, origin, notes).
    """
    notes = []
    name = device_id[4:] if device_id.upper().startswith("M3U-") else device_id
    configs = []
    try:
        configs.append(json.loads(_http_get(f"{dvr}/providers/m3u/sources/{urllib.parse.quote(name)}", 10)))
    except Exception as e:
        notes.append(f"source config: {e}")
        try:
            allsrc = json.loads(_http_get(f"{dvr}/providers/m3u/sources", 10))
            items = allsrc.values() if isinstance(allsrc, dict) else allsrc
            for it in items or []:
                if isinstance(it, dict) and name.lower() in json.dumps(it).lower():
                    configs.append(it)
        except Exception as e2:
            notes.append(f"source list: {e2}")
    for cfg in configs:
        strings = list(_walk_strings(cfg))
        for k, v in strings:                       # pasted playlist text
            if "#EXTINF" in v:
                entries = parse_m3u(v)
                if entries:
                    return entries, "pasted playlist in DVR source settings", notes
        for k, v in strings:                       # playlist URL
            if re.match(r"https?://", v) and (k.lower() in ("url", "source", "m3u", "playlist", "m3uurl")
                                              or re.search(r"\.m3u8?($|\?)|m3u|playlist", v, re.I)):
                try:
                    entries = parse_m3u(_http_get(v))
                    if entries:
                        return entries, "source playlist URL", notes
                except Exception as e:
                    notes.append(f"playlist URL: {e}")
        if not strings:
            notes.append("source config was empty")
    try:                                           # DVR's own export
        entries = parse_m3u(_http_get(f"{dvr}/devices/{urllib.parse.quote(device_id)}/channels.m3u"))
        if entries:
            return entries, "DVR export", notes
    except Exception as e:
        notes.append(f"DVR export: {e}")
    return [], None, notes


def reach_detail(url):
    """Why the DVR can't be reached, seen from this server: what its name resolves to here (in Docker that can
    differ from your computer) and what happened with each address. "" if that can't be worked out."""
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname or "", parts.port or (443 if parts.scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as e:
            return f"This server can't look up the name {host} ({e.strerror}). Try the DVR's IP address instead."
        seen, res = [], []
        for fam, _, _, _, sa in infos:
            if sa[0] in seen:
                continue
            seen.append(sa[0])
            try:
                with socket.socket(fam, socket.SOCK_STREAM) as so:
                    so.settimeout(3)
                    so.connect(sa)
                res.append(f"{sa[0]} accepts connections")
            except socket.timeout:
                res.append(f"{sa[0]} doesn't answer")
            except OSError as e:
                res.append(f"{sa[0]}: {(e.strerror or str(e)).lower()}")
        out = ("From this server, " + "; ".join(res)) if host in seen else f"From this server, {host} is " + "; ".join(res)
        if any(":" in a for a in seen) and any(":" in r.split(": ")[0] and ("unreachable" in r or "not supported" in r) for r in res):
            out += ". IPv6 doesn't work here, so use the DVR's IPv4 address"
        return out + "."
    except Exception:
        return ""


def log(msg):
    """One line in the container log (docker logs / Portainer → Logs)."""
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def host_alias():
    """The name a container uses for the machine it runs on, if it's in one."""
    for name, marker in (("host.containers.internal", "/run/.containerenv"), ("host.docker.internal", "/.dockerenv")):
        if os.path.exists(marker):
            try:
                socket.getaddrinfo(name, None)
                return name
            except OSError:
                return ""
    return ""


def host_alias_url(url):
    alias = host_alias()
    if not alias:
        return ""
    p = urllib.parse.urlsplit(url)
    if not p.hostname or p.hostname == alias:
        return ""
    return urllib.parse.urlunsplit((p.scheme, alias + (f":{p.port}" if p.port else ""), p.path, p.query, p.fragment))


def bareaddr(url):
    return re.sub(r"^https?://", "", url or "")


def normalise_dvr(addr: str) -> str:
    addr = addr.strip().rstrip("/")
    if not addr.startswith(("http://", "https://")):
        addr = "http://" + addr
    host = addr.split("://", 1)[1]
    if ":" not in host.split("/")[0]:
        addr += ":8089"
    return addr


# ------------------------------------------------- Guide (Gracenote) profiling
_guide_cache = {"at": 0, "data": None}
_guide_lock = threading.Lock()


def _xmltv_time(t):
    # "20250116123000 -0500" -> epoch seconds (offset ignored is fine for durations)
    try:
        return time.mktime(time.strptime(t[:14], "%Y%m%d%H%M%S"))
    except Exception:
        return None


def _profiles_from_xmltv(text):
    root = ET.fromstring(text)
    chans = {}
    for ch in root.iter("channel"):
        cid = ch.get("id", "")
        keys = {cid} | {(d.text or "").strip() for d in ch.findall("display-name")}
        chans[cid] = {"keys": sorted(k for k in keys if k), "total": 0, "cats": {}, "langs": {}}
    for pr in root.iter("programme"):
        c = chans.get(pr.get("channel", ""))
        if c is None:
            continue
        a, b = _xmltv_time(pr.get("start", "")), _xmltv_time(pr.get("stop", ""))
        dur = (b - a) if a and b and b > a else 1800
        c["total"] += dur
        for cat in {(x.text or "").strip() for x in pr.findall("category")}:
            if cat:
                c["cats"][cat] = c["cats"].get(cat, 0) + dur
        t = pr.find("title")
        lang = (t.get("lang") if t is not None else None) or ""
        if lang:
            c["langs"][lang[:2]] = c["langs"].get(lang[:2], 0) + dur
    return [c for c in chans.values() if c["total"]]


def _profiles_from_json(data):
    out = []

    def visit(node):
        if isinstance(node, dict):
            airings = node.get("Airings") or node.get("airings")
            if isinstance(airings, list):
                ch = node.get("Channel") or node.get("channel") or {}
                keys = {str(ch.get(k)) for k in ("Number", "Station", "ChannelID", "ID", "Name", "CallSign", "Callsign")
                        if isinstance(ch, dict) and ch.get(k) not in (None, "")}
                prof = {"keys": sorted(keys), "total": 0, "cats": {}, "langs": {}}
                for a in airings:
                    if not isinstance(a, dict):
                        continue
                    dur = a.get("Duration") or 1800
                    try:
                        dur = float(dur)
                    except Exception:
                        dur = 1800
                    prof["total"] += dur
                    if not keys and a.get("Channel"):
                        prof["keys"] = [str(a.get("Channel"))]
                    for cat in set((a.get("Categories") or []) + (a.get("Genres") or [])):
                        prof["cats"][cat] = prof["cats"].get(cat, 0) + dur
                if prof["total"] and prof["keys"]:
                    out.append(prof)
                return
            for v in node.values():
                visit(v)
        elif isinstance(node, list):
            for v in node:
                visit(v)

    visit(data)
    return out


def guide_profiles(dvr, hours=24):
    """What each channel airs over the next `hours`, as seconds per category/genre."""
    with _guide_lock:
        if _guide_cache["data"] and time.time() - _guide_cache["at"] < 3600:
            return _guide_cache["data"]
        notes, profiles, origin = [], [], None
        try:
            profiles = _profiles_from_xmltv(_http_get(f"{dvr}/devices/ANY/guide/xmltv?duration={hours * 3600}", 120))
            origin = "xmltv"
        except Exception as e:
            notes.append(f"xmltv: {e}")
        if not profiles:
            try:
                profiles = _profiles_from_json(json.loads(_http_get(f"{dvr}/devices/ANY/guide?duration={hours * 3600}", 120)))
                origin = "json"
            except Exception as e:
                notes.append(f"json: {e}")
        data = {"profiles": profiles, "origin": origin, "hours": hours, "notes": notes}
        if profiles:
            _guide_cache.update(at=time.time(), data=data)
        return data


# __UPDATER__

_img_cache = {}


def build_info():
    """What exactly is running. Docker images carry it from the GitHub build (LINEUP_BUILD_*); a git checkout
    is asked directly; otherwise just APP_VERSION."""
    env = {k: os.environ.get("LINEUP_BUILD_" + k.upper()) for k in ("ref", "commit", "built")}
    if env["commit"]:
        return {"version": APP_VERSION, "ref": env["ref"], "commit": env["commit"], "built": env["built"], "from": "Docker image"}
    if os.path.isdir(os.path.join(HERE, ".git")):
        import subprocess
        def git(*a):
            try:
                return subprocess.run(["git", "-C", HERE, *a], capture_output=True, text=True, timeout=5).stdout.strip() or None
            except Exception:
                return None
        commit = git("rev-parse", "HEAD")
        if commit:
            dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
            return {"version": APP_VERSION, "ref": git("describe", "--tags", "--exact-match") or git("rev-parse", "--abbrev-ref", "HEAD"),
                    "commit": commit, "built": git("log", "-1", "--format=%cI"), "from": "git checkout" + (" (with local changes)" if dirty else "")}
    return {"version": APP_VERSION, "ref": None, "commit": None, "built": None, "from": "file"}


def diagnostics(dvr):
    """A summary for bug reports: versions, source types and counts, layout shape, recent updates, problems.
    Leaves out addresses, source names and channel names, so it's safe to paste publicly."""
    import platform
    b = build_info()
    out = [f"Channels Lineup {APP_VERSION}{' · ' + str(b['ref']) if b['ref'] else ''}{' @ ' + b['commit'][:7] if b['commit'] else ''} ({b['from']}) · Python {platform.python_version()} · {platform.system()} {platform.machine()}"
           f"{' · Docker' if os.path.exists('/.dockerenv') else ''}"]
    try:
        if not dvr:
            raise DvrNotSetUp("no Channels DVR set yet")
        snap = current_snapshot(dvr)
        lay = read_layout() or {}
        lu = Lineup(snap, json.loads(json.dumps(lay)) if lay.get("groups") else None).attach()
        kind = lambda d: "antenna (HDHomeRun)" if is_hdhr(d) else "M3U playlist" if is_m3u(d) else (d.get("DeviceID") or "?").split("-")[0] + " (" + (d.get("Provider") or "other") + ")"
        out.append("Sources (priority order):")
        for i, d in enumerate(snap.devices):
            n = sum(1 for c in snap.ch.values() if c["deviceId"] == d["DeviceID"])
            flags = [f for f, on in (("offline", d["DeviceID"] in snap.offline), ("dynamic", d["DeviceID"] in (lay.get("dynamicSources") or {})),
                                     ("excluded", d["DeviceID"] in (lay.get("excludedSources") or []))) if on]
            out.append(f"  {i + 1}. {kind(d)}: {n} channels{' · ' + ', '.join(flags) if flags else ''}")
        L = lu.L
        rules = L.get("rules") or []
        lu.mark_dups()
        out.append(f"Channels: {len(snap.ch)} visible, {len(snap.hidden_uids)} hidden, {len(lu.missing)} missing · "
                   f"{len({id(v) for v in lu.dup_set.values()})} duplicate sets · "
                   f"{sum(1 for c in snap.ch.values() if c.get('stackOf'))} stacked copies")
        out.append(f"Layout: {len(L['groups'])} groups · rules: {sum(1 for r in rules if r.get('default') and not r.get('edited'))} default, "
                   f"{sum(1 for r in rules if r.get('edited'))} edited defaults, {sum(1 for r in rules if not r.get('default'))} your own · "
                   f"{len(L.get('members', {}).get('__unsorted') or [])} in Unsorted · stack mode {L.get('stackBy') or (snap.stack_found or {}).get('value') or 'number'}"
                   f" · auto-file new {'on' if L.get('autoNew') is not False else 'off'} · unsaved changes {'yes' if L.get('unsaved') else 'no'}")
        out.append(f"Collections managed: {1 if L.get('collection') else 0} main, {sum(1 for g in L['groups'] if (g.get('saveTo') or 'main') != 'main')} separate"
                   f"{' · ' + str(sum(1 for g in L['groups'] if g.get('collState') == 'deleted')) + ' deleted in Channels' if any(g.get('collState') == 'deleted' for g in L['groups']) else ''}")
        g = snap.guide_info or {}
        out.append(f"Guide data: {'loaded, ' + str(g.get('withListings')) + ' channels with listings' if snap.guide_loaded else 'not loaded yet'}"
                   f"{' · notes: ' + '; '.join(map(str, g.get('notes')))[:300] if g.get('notes') else ''}")
        if getattr(snap, "m3u_misses", None):
            out.append(f"Playlists that couldn't be read: {len(snap.m3u_misses)}")
        if Handler.img_error:
            out.append(f"Logo problem: {str(Handler.img_error)[:200]}")
    except Exception as e:
        out.append(f"({e})" if not dvr else f"(couldn't read the DVR: {type(e).__name__}: {e})")
    sch = Handler.scheduler.status() if getattr(Handler, "scheduler", None) else {}
    out.append(f"Automatic updates: {'every %d min' % sch['every'] if sch.get('every') else 'off'} ({sch.get('everyFrom')})")
    for r in (sch.get("history") or [])[:8]:
        out.append(f"  {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(r.get('finished') or 0))} {r.get('trigger')}: {r.get('status')}: {r.get('summary')}"
                   + "".join(f"\n      not saved: {x}" for x in r.get("skipped") or []))
    return "\n".join(out) + "\n"


class Handler(BaseHTTPRequestHandler):
    dvr = ""  # empty until an address is set (Settings, CHANNELS_DVR or the command line)
    dvr_default = ""
    dvr_default_from = ""
    img_error = ""
    server_version = "ChannelsLineup/1.0"

    def log_message(self, fmt, *args):
        if env("VERBOSE"):
            super().log_message(fmt, *args)

    # --- helpers ---------------------------------------------------------
    LAYOUT_OPS = ("open", "file-new", "match", "reset", "propose", "apply", "keep", "file-selected", "sort", "plan", "save",
                  "rules", "rules-preview", "rule-defaults")

    def _guesses(self, snap):
        """Where your rules put each channel now (after new playlist or guide data)."""
        lu = Lineup(snap, read_layout())
        return {"guesses": lu.guesses_json(), "guessesAsIs": lu.guesses_json(as_is=True), "guideTypes": lu.guide_json()}

    def _engine(self, op, method):
        """The page's view of the channels (see Snapshot in the update section)."""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        if op == "channels" and method == "GET":  # every channel, with playlist categories and the rules' guesses
            return self._send(200, json.dumps(current_snapshot(self.dvr, reload="reload" in q).to_json()))
        snap = current_snapshot(self.dvr)
        if op == "guide" and method == "GET":  # adds guide data (slow the first time: the DVR's XMLTV export)
            info = snap.load_guide(refresh="refresh" in q)
            return self._send(200, json.dumps(dict(self._guesses(snap), guide=info, channels=snap.derived_json())))
        if op == "ref-m3u" and method == "POST":  # category playlist
            url = (json.loads(self._body() or b"{}") or {}).get("url") or ""
            ok = snap.load_ref(url)
            return self._send(200 if ok else 502, json.dumps(dict(self._guesses(snap), summary=snap.ref_summary, error=snap.ref_error, channels=snap.derived_json())))
        if op == "import-m3u" and method == "POST":  # a playlist file picked in the page
            entries = parse_m3u((self._body() or b"").decode("utf-8", "replace"))
            matched, with_group = snap.import_m3u(entries)
            return self._send(200, json.dumps(dict(self._guesses(snap), entries=len(entries), matched=matched, withGroup=with_group, channels=snap.derived_json())))
        if op in self.LAYOUT_OPS and method == "POST":  # layout operations: read the file, change it, write it back
            body = json.loads(self._body() or b"{}") or {}
            with _layout_lock:
                lu, extra, write = Lineup(snap, read_layout()), {}, True
                if op == "reset":  # default groups, everything back in Unsorted; keeps the collection and the snapshot
                    old = lu.L
                    lu = Lineup(snap, dict(new_layout(), **{k: old[k] for k in ("collection", "collectionName", "known", "knownInfo", "rev") if k in old}))
                if op in ("open", "reset"):  # page load: new and missing channels, event sources, the collection's items
                    lu.open()
                    extra = {"arrived": lu.just_arrived, "removed": lu.removed, "removedNames": lu.removed_names,
                             "offlineKept": lu.offline_kept, "deleted": lu.notices.get("deleted") or []}
                else:
                    lu.attach()
                    lu.match_collection()
                if op == "file-new":  # once guide data is in: file the channels that just arrived
                    extra = {"placed": lu.file_new(body.get("uids") or [])}
                elif op == "match":  # the collection to save into changed (or the DVR's list of collections did)
                    extra = {"deleted": lu.reconcile_managed()}
                    lu.match_collection()
                elif op == "propose":  # {uids, asIs} or {dups: true}: suggested moves, nothing changes yet
                    extra, write = {"items": lu.propose_dups() if body.get("dups") else lu.propose(body.get("uids") or [], bool(body.get("asIs")))}, False
                elif op == "apply":  # {ticked: [...], unticked: [...]} from propose
                    extra = {"moved": lu.apply(body.get("ticked") or [], body.get("unticked") or [])}
                elif op == "keep":  # {uid}: keep this copy of a duplicated channel
                    extra = {"moved": lu.keep_copy(body.get("uid"))}
                elif op == "file-selected":  # {uids}
                    moved, none = lu.file_selected(body.get("uids") or [])
                    extra = {"moved": moved, "none": none}
                elif op == "sort":  # {gids, by}
                    for gid in body.get("gids") or []:
                        lu.sort_list(gid, body.get("by") or "number")
                elif op in ("rules", "rules-preview"):  # {gid, rules, settings}: a group's rules from the editor
                    old = lu.rules
                    lu.set_group_rules(body.get("gid"), body.get("rules") or [], body.get("settings"))
                    items = lu.rule_moves(old)
                    matches = lu.rule_matches(body.get("gid"))
                    extra = {"items": items, "matches": len(matches), "sample": matches[:8]}
                    write = op == "rules"
                elif op == "rule-defaults":  # {gid}: the default rules this group started with
                    extra, write = {"rules": default_rules_for(body.get("gid"), lu.L)}, False
                elif op == "plan":  # what Save would write (for the confirmation and Preview)
                    plan, sections = lu.plan()
                    extra, write = {"plan": plan, "sections": sections}, False
                elif op == "save":  # write every collection in the plan
                    plan, _ = lu.plan()
                    done, err = [], None
                    if not plan[0]["slug"]:
                        err = "Pick or create a collection first"
                    else:
                        for p in plan:
                            try:
                                lu.write(p); done.append({"name": p["name"], "items": len(p["items"]), "created": bool(p.get("create"))})
                            except Exception as e:
                                err = f"{p['name']}: {e}"; break
                    if not err:
                        lu.L["unsaved"] = False
                    lu.collections = None
                    extra = {"done": done, "error": err, "collections": lu.load_collections()}
                if write:
                    write_layout(lu.L)
            return self._send(200, json.dumps(dict(lu.page_json(), **extra)))
        if op == "versions" and method == "POST":  # {slug}: earlier versions of a collection the app overwrote
            slug = (json.loads(self._body() or b"{}") or {}).get("slug") or ""
            return self._send(200, json.dumps({"versions": [{"at": v["at"], "items": v["items"]} for v in read_backups(slug)]}))
        if op == "restore" and method == "POST":  # {slug, at}: put an earlier version back (backing up the current one)
            body = json.loads(self._body() or b"{}") or {}
            slug = body.get("slug") or ""
            v = next((v for v in read_backups(slug) if v["at"] == body.get("at")), None)
            if not v:
                return self._send(404, '{"error":"no such version"}')
            lu = Lineup(snap, read_layout())
            fresh = lu.get(f"/dvr/collections/channels/{urllib.parse.quote(slug)}") or {}
            backup_collection(slug, fresh.get("name") or v.get("name") or slug, fresh.get("items") or [])
            lu.put(f"/dvr/collections/channels/{urllib.parse.quote(slug)}", dict(fresh, items=v["items"]))
            # lastSaved is left alone: the app now sees the collection as changed in Channels, so a save asks
            # before overwriting it and scheduled updates leave it as restored
            return self._send(200, json.dumps({"ok": True, "items": len(v["items"])}))
        if op == "analyze" and method == "POST":  # stacks and duplicate sets, for the given settings
            L = json.loads(self._body() or b"{}") or {}
            return self._send(200, json.dumps(analyze_dups(snap.ch, snap.prio, L, (snap.stack_found or {}).get("value"))))
        return self._send(404, '{"error":"unknown engine call"}')

    def _send(self, code, body=b"", ctype="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else None

    def _proxy(self, method):
        url = self.dvr + self.path
        data = self._body()
        req = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        try:
            with _urlopen(req, 30) as r:
                self._send(r.status, r.read(), r.headers.get("Content-Type", "application/json"))
        except urllib.error.HTTPError as e:
            self._send(e.code, e.read() or json.dumps({"error": str(e)}))
        except Exception as e:  # DVR unreachable, timeout, etc.
            why = getattr(e, "reason", None) or e
            detail = reach_detail(self.dvr)
            print(f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)} ({method} {self.path.split('?')[0]}): {why}. {detail}", file=sys.stderr, flush=True)
            self._send(502, json.dumps({"error": f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)}. " + (detail or str(why))}))

    def _foreign_origin(self, method):
        """A change requested by some other website's page (a browser on your network can be told to send one):
        browsers say which page a request comes from, so only the app's own page may change things.
        Requests without an Origin (curl, scripts) aren't from a web page and are allowed."""
        if method == "GET":
            return False
        origin = self.headers.get("Origin")
        if not origin:
            return False
        return urllib.parse.urlsplit(origin).netloc.lower() != (self.headers.get("Host") or "").lower()

    def _route(self, method):
        path = self.path.split("?", 1)[0]
        if self._foreign_origin(method):
            return self._send(403, json.dumps({"error": "Changes are only accepted from Channels Lineup's own page."}))
        if method == "GET" and path in ("/", "/index.html"):
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if path == "/local/config" and method == "GET":
            return self._send(200, json.dumps({"dvr": self.dvr, "imgError": Handler.img_error, "version": APP_VERSION, "build": build_info(),
                                            "dvrFrom": "app" if read_state().get("dvr") else Handler.dvr_default_from, "dvrDefault": Handler.dvr_default, "dvrDefaultFrom": Handler.dvr_default_from,
                                            "python": sys.version.split()[0], "hostAlias": "host.containers.internal" if os.path.exists("/run/.containerenv") else "host.docker.internal" if os.path.exists("/.dockerenv") else ""}))
        if path == "/local/dvr" and method in ("POST", "PUT"):  # Settings → Channels DVR: {dvr} (null = back to the default)
            body = json.loads(self._body() or b"{}") or {}
            want = (body.get("dvr") or "").strip() or None
            if not want and not Handler.dvr_default:
                return self._send(400, json.dumps({"error": "Enter your Channels DVR's address, e.g. 192.168.1.50:8089."}))
            try:
                addr = normalise_dvr(want) if want else Handler.dvr_default
                with _urlopen(addr + "/devices", 6) as r:
                    n = len(json.load(r))
            except DvrNotSetUp as e:
                return self._send(502, json.dumps({"error": str(e)[0].upper() + str(e)[1:]}))
            except Exception as e:
                why = getattr(e, "reason", None) or e
                detail = reach_detail(addr) if isinstance(e, (urllib.error.URLError, OSError)) and not isinstance(e, urllib.error.HTTPError) else ""
                msg = f"No Channels DVR answered at {bareaddr(addr)}. " + (detail or str(why))
                print(f"{msg} ({type(e).__name__}: {why})", file=sys.stderr, flush=True)
                return self._send(502, json.dumps({"error": msg}))
            if method == "PUT":  # connect: remember it and switch everything over
                st = read_state()
                if want:
                    st["dvr"] = want
                else:
                    st.pop("dvr", None)
                write_state(st)
                Handler.dvr = Handler.scheduler.dvr = addr
                _snapshot["snap"] = None
                _guide_cache["at"] = 0
            if method == "PUT":
                print(f"Connected to Channels DVR at {addr} ({n} source{'s' if n != 1 else ''}), set in the app.", flush=True)
            return self._send(200, json.dumps({"ok": True, "dvr": addr, "sources": n}))
        if not Handler.dvr and (path.startswith(("/local/engine/",) + PROXY_PREFIXES) or path == "/settings"
                                or (path == "/local/update" and method == "POST")):
            return self._send(409, json.dumps({"error": "No Channels DVR set yet. Enter its address to get started.", "needsDvr": True}))
        if path == "/local/diagnostics" and method == "GET":
            return self._send(200, diagnostics(self.dvr), "text/plain; charset=utf-8")
        if path == "/local/layout":
            with _layout_lock:
                if method == "GET":
                    if os.path.exists(LAYOUT_FILE):
                        with open(LAYOUT_FILE, "rb") as f:
                            return self._send(200, f.read())
                    return self._send(200, "null")
                if method == "PUT":
                    lay = json.loads(self._body() or b"null")
                    if not isinstance(lay, dict):
                        return self._send(400, '{"error":"layout must be an object"}')
                    cur = (read_layout() or {}).get("rev") or 0
                    if "rev" in lay and (lay.get("rev") or 0) != cur:  # changed by the scheduled update since the page loaded it
                        return self._send(409, json.dumps({"error": "layout changed by the scheduled update", "rev": cur}))
                    return self._send(200, json.dumps({"ok": True, "rev": write_layout(lay)}))
        if path == "/local/help" and method == "GET":
            return self._send(200, GUIDE, "text/markdown; charset=utf-8")
        if path.startswith("/local/engine/"):
            op, t0 = path[len("/local/engine/"):], time.time()
            try:
                return self._engine(op, method)
            finally:
                log(f"{op}: {(time.time() - t0) * 1000:.0f} ms")
        if path.startswith("/local/m3u/") and method == "GET":
            dev = urllib.parse.unquote(path[len("/local/m3u/"):])
            entries, origin, notes = m3u_for_device(self.dvr, dev)
            return self._send(200, json.dumps({"entries": entries, "origin": origin, "notes": notes}))
        if path == "/local/guide-profile" and method == "GET":
            if "refresh" in self.path:
                _guide_cache["at"] = 0
            return self._send(200, json.dumps(guide_profiles(self.dvr)))
        if path == "/local/img" and method == "GET":  # same-origin copy of a channel logo, so the page can tell dark logos from light ones
            url = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("u") or [""])[0]
            if not re.match(r"https?://", url):
                return self._send(400, "{}")
            hit = _img_cache.get(url)
            if hit is None:
                hit = (b"", "")
                # In a container, a logo served from this same machine by its LAN name may not be reachable
                # (Podman maps that address to the container itself): then try the host alias.
                import errno
                tries = [url, url]
                while tries:
                    u = tries.pop(0)
                    try:
                        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (ChannelsLineup)"})
                        with _urlopen(req, 8) as r:
                            hit = (r.read(2_000_000), r.headers.get("Content-Type", "image/png"))
                        break
                    except Exception as e:
                        if u != url:
                            break
                        if Handler.img_error != f"{type(e).__name__}: {e}"[:300]:
                            log(f"Logo couldn't be fetched ({urllib.parse.urlsplit(url).netloc}): {type(e).__name__}: {e}")
                        Handler.img_error = f"{type(e).__name__}: {e}"[:300]
                        code = getattr(getattr(e, "reason", None), "errno", None)
                        if code in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ECONNREFUSED) and host_alias_url(url):
                            tries = [host_alias_url(url)]  # unreachable by name: try the host alias instead
                        else:
                            time.sleep(0.2)
                if hit[0]:
                    if len(_img_cache) > 3000:
                        _img_cache.clear()
                    _img_cache[url] = hit
            if not hit[0]:
                return self._send(404, "{}")
            self.send_response(200); self.send_header("Content-Type", hit[1]); self.send_header("Content-Length", str(len(hit[0])))
            self.send_header("Cache-Control", "max-age=86400"); self.end_headers(); self.wfile.write(hit[0]); return
        if path == "/local/fetch-m3u" and method == "GET":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            url = (q.get("url") or [""])[0]
            if not re.match(r"https?://", url):
                return self._send(400, '{"error":"url must start with http:// or https://"}')
            try:
                return self._send(200, json.dumps({"entries": parse_m3u(_http_get(url, 60)), "origin": url}))
            except Exception as e:
                return self._send(502, json.dumps({"error": f"Couldn't fetch {url}: {e}"}))
        if path == "/local/parse-m3u" and method == "POST":
            text = (self._body() or b"").decode("utf-8", "replace")
            return self._send(200, json.dumps({"entries": parse_m3u(text), "origin": "uploaded file"}))
        if path == "/local/update":
            sch = Handler.scheduler
            if method == "GET":
                return self._send(200, json.dumps(sch.status()))
            if method == "POST":  # Update now
                rec = sch.run("manual")
                if rec is None:
                    return self._send(409, json.dumps({"error": "an update is already running"}))
                return self._send(200, json.dumps(rec))
            if method == "PUT":  # {"every": minutes, 0 = off, null = back to the default}
                body = json.loads(self._body() or b"{}")
                st = read_state()
                if body.get("every") is None:
                    st.pop("every", None)
                else:
                    st["every"] = max(0, int(body["every"]))
                write_state(st)
                return self._send(200, json.dumps(sch.status()))
        if path == "/settings":  # read-only: used for the DVR's source priority
            return self._proxy("GET") if method == "GET" else self._send(405, '{"error":"read only"}')
        if path.startswith(PROXY_PREFIXES):
            return self._proxy(method)
        self._send(404, '{"error":"not found"}')

    def _safe_route(self, method):
        """Any failure becomes a readable error for the page instead of a dropped connection."""
        try:
            self._route(method)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser went away
        except DvrNotSetUp as e:
            self._send(502, json.dumps({"error": str(e)[0].upper() + str(e)[1:]}))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            why = getattr(e, "reason", None) or e
            detail = reach_detail(self.dvr) if Handler.dvr else ""
            print(f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)} ({self.command} {self.path.split('?')[0]}): {why}. {detail}", file=sys.stderr, flush=True)
            self._send(502, json.dumps({"error": f"Couldn't reach the Channels DVR at {bareaddr(self.dvr)}. " + (detail or str(why))}))
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._send(500, json.dumps({"error": f"Something went wrong: {type(e).__name__}: {e}"}))

    def do_GET(self):
        self._safe_route("GET")

    def do_PUT(self):
        self._safe_route("PUT")

    def do_POST(self):
        self._safe_route("POST")

    def do_DELETE(self):
        self._safe_route("DELETE")


def main():
    ap = argparse.ArgumentParser(description="Channels Lineup: group and order Channels DVR channels into channel collections.")
    ap.add_argument("dvr", nargs="?", default=None,
                    help="Channels DVR address, e.g. 192.168.1.50 or 192.168.1.50:8089 (default: $CHANNELS_DVR; if neither is "
                         "given, the page asks for it. An address chosen in the app's Settings wins)")
    ap.add_argument("--port", type=int, default=int(env("PORT") or "8189"), help="Port for this page (default 8189)")
    ap.add_argument("--host", default=env("HOST") or "127.0.0.1",
                    help="Interface to listen on (default 127.0.0.1; use 0.0.0.0 to open from other devices, e.g. in Docker)")
    ap.add_argument("--no-browser", action="store_true", default=bool(env("NO_BROWSER")),
                    help="Don't open a browser automatically")
    a = ap.parse_args()
    given = (a.dvr or "").strip()
    from_env = (os.environ.get("CHANNELS_DVR") or "").strip()
    Handler.dvr_default = normalise_dvr(given or from_env) if (given or from_env) else ""
    Handler.dvr_default_from = "command line" if given else "CHANNELS_DVR" if from_env else ""
    saved = read_state().get("dvr")  # chosen in the app (Settings → Channels DVR): wins over the above
    Handler.dvr = normalise_dvr(saved) if saved else Handler.dvr_default
    Handler.scheduler = Scheduler(Handler.dvr)
    if not Handler.dvr:
        print("No Channels DVR set yet: open the page and enter its address.", flush=True)
    else:
        try:
            with _urlopen(Handler.dvr + "/devices", 5) as r:
                n = len(json.load(r))
            print(f"Connected to Channels DVR at {Handler.dvr} ({n} source{'s' if n != 1 else ''})"
                  f"{' (address set in the app)' if saved else ''}.", flush=True)
        except Exception as e:
            print(f"Warning: couldn't reach Channels DVR at {Handler.dvr} ({e}).", file=sys.stderr)
            print("The page will still start; check the address in the app's Settings if channels don't load.", file=sys.stderr)

    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    Handler.scheduler.start()
    every, src = Handler.scheduler.every()
    print(f"Scheduled update: {'every %d min' % every if every else 'off'} ({ {'app': 'set in the app', 'env': 'UPDATE_EVERY', 'default': 'default'}[src] })", flush=True)
    url = f"http://localhost:{a.port}/"
    print(f"Channels Lineup running at {url}  (listening on {a.host}; layout in {LAYOUT_FILE})  (Ctrl+C to stop)", flush=True)
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
