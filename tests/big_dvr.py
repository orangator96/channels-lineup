#!/usr/bin/env python3
"""A fake Channels DVR for scale and realism tests (port 18089, like src/mock_dvr.py).

  python3 tests/big_dvr.py --channels 5000        synthetic lineup: antennas, TVE, playlists with groups,
                                                   duplicates across sources, guide data for most channels
  python3 tests/big_dvr.py --channels 2500 --slow 4   the same, with playlists and guide data 4 s late
  python3 tests/big_dvr.py --layout layout.json   rebuild a DVR from a layout file's channel snapshot
                                                   (names, numbers, logos, sources): no real DVR needed
"""
import argparse, json, random, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ap = argparse.ArgumentParser()
ap.add_argument("--channels", type=int, default=0)
ap.add_argument("--layout")
ap.add_argument("--port", type=int, default=18089)
ap.add_argument("--slow", type=float, default=0, help="seconds to delay playlists, station details and guide data (load-time tests)")
a = ap.parse_args()
R = random.Random(7)

devices, chans, playlists, colls, programmes, badges = [], {}, {}, [], [], {}
WORDS = ("News Sports Movies Kids Music Comedy Drama Classic Western Travel Food Science History Nature Auto Golf Soccer Tennis "
         "Racing Fight Crime Mystery Reality Retro Anime Weather Business Faith Latino Cartoon Docs Home Garden Fashion Gaming").split()
GROUPS = ["News", "Sports", "Movies", "Kids", "Music", "Comedy", "Lifestyle", "Documentary", "Entertainment", "Classic TV",
          "Spanish", "Religious", "Weather", "Anime", "Gaming", "USA | Sports", "Uncategorized"]
GUIDE = [["News"], ["Sports event", "Basketball"], ["Movie", "Drama"], ["Children", "Animated"], ["Music"], ["Series", "Comedy"],
         ["Cooking"], ["Documentary"], ["Series", "Drama"], ["Sitcom"], ["Religious"], ["Weather"]]

if a.layout:
    L = json.load(open(a.layout))
    info = L.get("knownInfo") or {}
    for uid in L.get("known") or info:
        if "|" not in uid or uid.startswith("missing|"):
            continue
        dev, cid = uid.split("|", 1)
        k = info.get(uid) or {}
        if dev not in chans:
            chans[dev] = []
            devices.append({"DeviceID": dev, "FriendlyName": k.get("source") or dev,
                            **({"Provider": "m3u"} if dev.upper().startswith("M3U-") else {})})
        # logos: generated text badges (the layout's logo URLs may point at hosts on its owner's network)
        logo = f"http://127.0.0.1:{a.port}/badge/{len(sum(chans.values(), []))}.svg" if k.get("logo") else ""
        badges[logo.rsplit("/", 1)[-1]] = k.get("name") or cid
        ch = {"ID": cid, "GuideNumber": k.get("number") or cid, "GuideName": k.get("name") or cid, "Logo": logo}
        if k.get("hdhr"):
            ch = {"GuideNumber": k.get("number") or cid, "GuideName": k.get("name") or cid, "Logo": logo}
        chans[dev].append(ch)
    if L.get("collection"):
        items = (L.get("lastSaved") or {}).get(L["collection"]) or []
        colls.append({"slug": L["collection"], "name": L.get("collectionName") or L["collection"], "items": items})
else:
    n = a.channels
    # sources in priority order: 2 antennas, 2 TVE, then playlists
    plan = [("1070BE07", "HDHomeRun QUATRO", 0.02), ("10A1B2C3", "HDHomeRun FLEX", 0.02), ("TVE-YouTubeTV", "YouTube TV", 0.12),
            ("TVE-Sling", "Sling", 0.10)] + [(f"M3U-Feed{i}", f"Playlist {i}", 0.74 / 8) for i in range(8)]
    stations = [str(10000 + i) for i in range(int(n * 0.7))]
    nets = ["ABC", "CBS", "NBC", "FOX", "PBS", "CW", "ION", "MeTV"]
    for dev, name, share in plan:
        devices.append(dict({"DeviceID": dev, "FriendlyName": name}, **({"Provider": "m3u"} if dev.startswith("M3U") else {})))
        lst, m3u = [], ["#EXTM3U"]
        for i in range(max(3, int(n * share))):
            st = R.choice(stations) if R.random() < 0.8 else None
            nm = f"{R.choice(WORDS)} {R.choice(WORDS)}{'' if R.random() < 0.7 else ' HD'}"
            if dev[0].isdigit():
                net = R.choice(nets)
                c = {"GuideNumber": f"{R.randint(2, 69)}.{R.randint(1, 6)}", "GuideName": f"W{net[:2]}{R.randint(10, 99)}", "Affiliate": net if R.random() < 0.6 else ""}
            else:
                c = {"ID": f"{dev}-{i}", "GuideNumber": str(100 + len(lst) + 1000 * plan.index((dev, name, share))), "GuideName": nm}
            if st:
                c["Station"] = st
            lst.append(c)
            if dev.startswith("M3U"):
                g = R.choice(GROUPS)
                m3u.append(f'#EXTINF:-1 channel-id="{c["ID"]}" tvg-chno="{c["GuideNumber"]}"' + (f' tvc-guide-stationid="{st}"' if st else "")
                           + f' group-title="{g}",{nm}')
                m3u.append("http://x")
            if st and R.random() < 0.6:
                programmes.append((st, c.get("GuideNumber"), R.choice(GUIDE)))
        chans[dev] = lst
        if dev.startswith("M3U"):
            playlists[name] = "\n".join(m3u) + "\n"
    colls.append({"slug": "all", "name": "All Channels", "items": []})


def xmltv():
    out = ['<?xml version="1.0"?><tv>']
    seen = set()
    for st, num, cats in programmes:
        if st in seen:
            continue
        seen.add(st)
        out.append(f'<channel id="{st}"><display-name>{st}</display-name><display-name>{num}</display-name></channel>')
        for h in range(0, 24, 4):
            c = "".join(f"<category>{x}</category>" for x in cats)
            out.append(f'<programme channel="{st}" start="20261202{h:02d}0000 +0000" stop="{"20261203000000" if h + 4 == 24 else f"20261202{h + 4:02d}0000"} +0000"><title lang="en">Show</title>{c}</programme>')
    out.append("</tv>")
    return "\n".join(out)


XML = xmltv()


class H(BaseHTTPRequestHandler):
    def log_message(self, *x):
        pass

    def send(self, body, code=200, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/devices":
            return self.send(json.dumps(devices))
        m = re.match(r"^/devices/([^/]+)/channels$", p)
        if m:
            return self.send(json.dumps(chans.get(m.group(1), [])))
        if a.slow and (p.startswith(("/providers/m3u/", "/devices/ANY/guide", "/dvr/guide/stations"))):
            time.sleep(a.slow)
        if p.startswith("/devices/ANY/guide/xmltv"):
            return self.send(XML, ctype="application/xml")
        m = re.match(r"^/providers/m3u/sources/(.+)$", p)
        if m:
            name = __import__("urllib.parse").parse.unquote(m.group(1))
            return self.send(json.dumps({"name": name, "text": playlists.get(name, "")}))
        m = re.match(r"^/badge/(.+\.svg)$", p)
        if m:
            name = badges.get(m.group(1), "?")
            words = re.sub(r"\((east|west|hd)\)|\bHD\b", "", name, flags=re.I).split()
            text = (words[0][:6] if len(words) == 1 else "".join(w[0] for w in words[:4])).upper().replace("&", "&amp;").replace("<", "")
            hue = sum(map(ord, name)) * 47 % 360
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="60"><rect x="4" y="8" width="112" height="44" rx="10" '
                   f'fill="hsl({hue},55%,42%)"/><text x="60" y="38" font-family="Helvetica,Arial,sans-serif" font-size="22" font-weight="700" '
                   f'fill="#fff" text-anchor="middle">{text}</text></svg>')
            return self.send(svg, ctype="image/svg+xml")
        if p == "/settings":
            return self.send(json.dumps({f"device.priority.{d['DeviceID']}": str(100 - i) for i, d in enumerate(devices)}))
        if p == "/dvr/collections/channels":
            return self.send(json.dumps(colls))
        m = re.match(r"^/dvr/collections/channels/(.+)$", p)
        if m:
            c = next((c for c in colls if c["slug"] == m.group(1)), None)
            return self.send(json.dumps(c) if c else '{"error":"not found"}', 200 if c else 404)
        self.send("{}", 404)

    def do_PUT(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s = self.path.rsplit("/", 1)[1]
        for i, c in enumerate(colls):
            if c["slug"] == s:
                colls[i] = b
                return self.send(json.dumps(b))
        self.send("{}", 404)

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        c = {"slug": re.sub(r"[^a-z0-9]+", "-", b["name"].lower()), "name": b["name"], "items": []}
        colls.append(c)
        self.send(json.dumps(c))


print(f"fake DVR: {len(devices)} sources, {sum(map(len, chans.values()))} channels, {len(programmes)} with guide data", flush=True)
ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
