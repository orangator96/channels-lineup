import json, zlib, struct
def _png(rgba, w=40, h=20):
    rows=b""
    for y in range(h):
        rows+=b"\x00"+b"".join(bytes(rgba(x,y)) for x in range(w))
    def ch(t,d): c=struct.pack(">I",len(d))+t+d; return c+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+ch(b"IHDR",struct.pack(">IIBBBBB",w,h,8,6,0,0,0))+ch(b"IDAT",zlib.compress(rows))+ch(b"IEND",b"")
# dark text-like logo on transparency, and a white one
DARK=_png(lambda x,y:(10,10,10,255) if 8<x<32 and 5<y<15 else (0,0,0,0))
PADDED=_png(lambda x,y:(240,240,240,255) if 30<x<50 and 25<y<35 else (0,0,0,0), 80, 60)
WHITE=_png(lambda x,y:(250,250,250,255) if 8<x<32 and 5<y<15 else (0,0,0,0))
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
devices=[{"DeviceID":"1053C0CA","FriendlyName":"HDHomeRun FLEX","Model":"HDFX-4K"},{"DeviceID":"TVE-Comcast","FriendlyName":"TVE","Provider":"tve","Model":"HDHomeRun-compatible","BaseURL":"http://hdhr.local"},{"DeviceID":"M3U-Pluto","FriendlyName":"Pluto","Provider":"m3u"}]
chans={"1053C0CA":[{"ID":"x%d"%i,"GuideNumber":n,"GuideName":nm} for i,(n,nm) in enumerate([("2.1","WCBS"),("4.1","WNBC"),("7.1","WABC"),("13.1","WNET"),("13.2","PBS Kids")])],
"TVE-Comcast":[{"ID":k.lower().replace(' ',''),"GuideNumber":str(100+i),"GuideName":k,"Hidden":k=="QVC"} for i,k in enumerate(["CNN","ESPN","ESPN2","HBO","Disney Channel","HGTV","Food Network","History","MTV","TNT","USA Network","QVC","Univision","MeTV","FS1","MSNBC","Nickelodeon","Bravo","Some Random"])],
"M3U-Pluto":[{"ID":"pluto%d"%i,"GuideNumber":str(1000+i),"GuideName":k} for i,k in enumerate(["Pluto TV Movies","CNN","Classic TV Westerns","Pluto Comedy"])]}
devices.append({"DeviceID":"M3U-IPTV","FriendlyName":"IPTV","Provider":"m3u"})
chans["M3U-IPTV"]=[{"ID":"iptv-%d"%i,"GuideNumber":str(2000+i),"GuideName":k} for i,k in enumerate(["Zeta One","Gamma Plus","Omega Live","Quirky TV"])]
PLUTO="""#EXTM3U
#EXTINF:-1 channel-id="pluto0" tvg-chno="1000" group-title="Movies" tvg-description="Hollywood hits and hidden gems, all day.",Pluto TV Movies
http://x
#EXTINF:-1 channel-id="pluto1" tvg-chno="1001" group-title="News + Opinion",CNN
http://x
#EXTINF:-1 channel-id="pluto2" tvg-chno="1002" group-title="Classic TV",Classic TV Westerns
http://x
#EXTINF:-1 channel-id="pluto3" tvg-chno="1003" group-title="Comedy",Pluto Comedy
http://x
"""
IPTV="""#EXTM3U
#EXTINF:-1 channel-id="iptv-0" tvg-chno="2000" group-title="USA | Sports",Zeta One
http://y
#EXTINF:-1 channel-id="iptv-1" tvg-chno="2001" tvc-guide-genres="Children",Gamma Plus
http://y
#EXTINF:-1 tvg-chno="2002" group-title="Anime",Omega Live
http://y
#EXTINF:-1 channel-id="iptv-3" group-title="Weather",Quirky TV
http://y
"""
for c in chans["TVE-Comcast"]: c["Station"]=str(50000+int(c["GuideNumber"]))
chans["TVE-Comcast"].append({"ID":"cbsn","GuideNumber":"6766","GuideName":"CBSNEWS","Station":"104846","Hidden":True})
chans["M3U-Pluto"].append({"ID":"pluto-cbsn","GuideNumber":"1106","GuideName":"CBS News 24/7","Station":"104846"})
chans["1053C0CA"].append({"ID":"fox28","GuideNumber":"22.2","GuideName":"FOX28","Station":"44445"})
chans["1053C0CA"].append({"ID":"kzrx","GuideNumber":"32.1","GuideName":"KZRX-LD","Station":"44446"})
chans["1053C0CA"].append({"ID":"wxyz","GuideNumber":"9.1","GuideName":"WXYZ","Station":"44447","Affiliate":"ABC"})
chans["1053C0CA"].append({"ID":"metv-ota","GuideNumber":"4.2","GuideName":"MeTV","Station":"33333"})
chans["1053C0CA"].append({"ID":"comet","GuideNumber":"7.3","GuideName":"Comet","Station":"33334"})
chans["1053C0CA"].append({"ID":"mystery-sub","GuideNumber":"7.4","GuideName":"Zzq","Station":"33335"})
chans["1053C0CA"].append({"ID":"cbs-a","GuideNumber":"2.2","GuideName":"CBS","Station":"11111"})
chans["TVE-Comcast"].append({"ID":"cbs-b","GuideNumber":"160","GuideName":"CBS","Station":"22222"})
chans["TVE-Comcast"].append({"ID":"cbs-c","GuideNumber":"161","GuideName":"CBS HD","Station":"11111"})
chans["M3U-IPTV"].append({"ID":"iptv-cbs","GuideNumber":"2010","GuideName":"CBS"})
chans["TVE-Comcast"].append({"ID":"mystery","GuideNumber":"150","GuideName":"XYZ Network","Station":"77777"})
chans["TVE-Comcast"].append({"ID":"weird","GuideNumber":"151","GuideName":"QQQ","Station":"88888"})
REF="""#EXTM3U
#EXTINF:-1 channel-id="fubo.1" tvc-guide-stationid="77777" group-title="Science;Documentary",Some Other Name
http://z
"""
XMLTV="""<?xml version="1.0"?><tv>
<channel id="c321"><display-name>32.1</display-name><display-name>KZRX-LD</display-name></channel>
<programme channel="c321" start="20261202000000 -0500" stop="20261202220000 -0500"><title lang="en">Fight Night</title><category>Sports event</category><category>Boxing</category></programme>
<channel id="c21x"><display-name>2.1</display-name></channel>
<programme channel="c21x" start="20261202000000 -0500" stop="20261202200000 -0500"><title lang="en">Local News</title><category>News</category></programme>
<channel id="88888"><display-name>QQQ</display-name></channel>
<channel id="c118"><display-name>118</display-name><display-name>Some Random</display-name></channel>
<programme channel="88888" start="20261202000000 -0500" stop="20261202120000 -0500"><title lang="en">Big Game</title><category>Sports event</category><category>Basketball</category></programme>
<programme channel="88888" start="20261202120000 -0500" stop="20261202130000 -0500"><title lang="en">Talk</title><category>Series</category><category>Talk</category></programme>
<programme channel="c118" start="20261202000000 -0500" stop="20261202200000 -0500"><title lang="en">Film</title><category>Movie</category><category>Drama</category></programme>
<programme channel="c118" start="20261202200000 -0500" stop="20261202230000 -0500"><title lang="en">Show</title><category>Series</category><category>Drama</category></programme>
</tv>"""
devices.append({"DeviceID":"M3U-Events","FriendlyName":"Events","Provider":"m3u"})
def events():
    import os
    names=json.load(open("/tmp/events.json")) if os.path.exists("/tmp/events.json") else ["Game A","Game B","Game C"]
    return [{"ID":"ev-"+n.replace(" ","").lower(),"GuideNumber":str(5000+i),"GuideName":n} for i,n in enumerate(names)]
import os as _os
if _os.environ.get("MANY"):
    for i in range(30): devices.append({"DeviceID":f"M3U-Src{i}","FriendlyName":f"FastChannels Feed With A Long Name {i}","Provider":"m3u"})
devices.append({"DeviceID":"1053C0CB","FriendlyName":"HDHomeRun DUO"})
chans["1053C0CB"]=[{"ID":"wcbs2","GuideNumber":"2.1","GuideName":"WCBS","Station":"60001"},{"ID":"wnbc2","GuideNumber":"4.1","GuideName":"WNBC","Station":"60002"}]
for c in chans["1053C0CA"]:
    if c["GuideName"]=="WCBS": c["Station"]="60001"
    if c["GuideName"]=="WNBC": c["Station"]="60002"
for c in chans["TVE-Comcast"]:
    if c["GuideName"]=="CNN": c["Logo"]="http://127.0.0.1:18089/logo/dark.png"
    if c["GuideName"]=="ESPN": c["Logo"]="http://127.0.0.1:18089/logo/white.png"
    if c["GuideName"]=="HBO": c["Logo"]="http://127.0.0.1:18089/logo/padded.png"
    if c["GuideName"]=="TNT": c["Logo"]="http://127.0.0.1:18089/logo/missing-via-proxy.png"
colls=[{"slug":"all","name":"All","items":["7.1","cnn","2.1","espn","ghostchan"]},{"slug":"news","name":"News","items":["cnn"]}]
class H(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def j(self,o,c=200):
        b=json.dumps(o).encode();self.send_response(c);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        p=self.path
        if p=="/devices":return self.j(devices)
        if p=="/dvr/events/subscribe" and _os.environ.get("MOCK_EVENTS"):  # a few events, then an open stream
            import time as _t
            self.send_response(200); self.send_header("Content-Type","text/event-stream"); self.end_headers()
            if _os.environ.get("MOCK_EVENTS")=="odd":  # a messy stream: the server must find the real events in it
                for chunk in [b"data: not json\n\n", b"x"*(3<<20), b"\n", b'data: {"Type":"devices.u', b'pdated","Name":"M3U-Split"}\r', b"\n\r\n",
                              b'data: {"Type":"bare.cr","Name":"M3U-CR"}\r\r', b'data: {"Type":\ndata: "multi.line"}\n\n',
                              b'data: {"Type":"ctrl\\u0000\\n.chars","Name":"' + b"N"*500 + b'"}\n\n', b"data: [1,2]\n\n", b"data: null\n\n", "data: {\"Type\":\"unicod\u00e9.\U0001F4E1\"}\n\n".encode()]:
                    self.wfile.write(chunk); self.wfile.flush(); _t.sleep(0.05)
            for ev in [{"Type":"hello"},{"Type":"activities.set","Name":"6-stream-1"},{"Type":"channels.updated","Name":"M3U-Test"}]:
                self.wfile.write(("data: "+json.dumps(ev)+"\n\n").encode()); self.wfile.flush()
            try:
                while True: _t.sleep(5); self.wfile.write(b": ping\n\n"); self.wfile.flush()
            except Exception: return
        if p.startswith("/devices/") and p.endswith("/channels"):
            import os
            if os.path.exists("/tmp/fail_"+p.split("/")[2]): return self.j({"error":"boom"},500)
            lst=list(chans.get(p.split("/")[2],[])) if p.split("/")[2]!="M3U-Events" else events()
            if p.split("/")[2]=="TVE-Comcast" and os.path.exists("/tmp/extra.json"):
                ex=json.load(open("/tmp/extra.json")); lst=[c for c in lst if c["GuideName"] not in ex["remove"]]+ex["add"]
            return self.j(lst)
        if p=="/providers/m3u/sources/Pluto":return self.j({"name":"Pluto","url":"http://127.0.0.1:18089/pluto.m3u"})
        if p=="/providers/m3u/sources/IPTV":return self.j({"name":"IPTV","text":IPTV})
        if p=="/ref.m3u" or p.startswith("/devices/ANY/guide/xmltv"):
            b=(REF if p=="/ref.m3u" else XMLTV).encode();self.send_response(200);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b);return
        if p=="/pluto.m3u":
            b=PLUTO.encode();self.send_response(200);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b);return
        if p.startswith("/logo/"):
            b=DARK if "dark" in p else PADDED if "padded" in p else WHITE; self.send_response(200); self.send_header("Content-Type","image/png"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        if p=="/settings": return self.j({"device.priority.TVE-Comcast":"13","device.priority.M3U-Pluto":"12","device.priority.1053C0CA":"11","some.other":"x", **({"client.stack_duplicates":"guide"} if __import__("os").path.exists("/tmp/stackguide") else {}), **({"clients.settings.global.lineup.merge_mode":"guide"} if __import__("os").path.exists("/tmp/mergemode") else {})})
        if p=="/mock/rename":
            colls[0]["slug"]="all-renamed"; colls[0]["name"]="Everything"; return self.j({})
        if p=="/mock/rename-keep-slug":
            colls[0]["name"]="Everything 2"; return self.j({})
        if p=="/dvr/collections/channels":return self.j(colls)
        if p.startswith("/dvr/collections/channels/"):
            s=p.rsplit("/",1)[1];c=[c for c in colls if c["slug"]==s];return self.j(c[0]) if c else self.j({"error":"nf"},404)
        self.j({},404)
    def do_PUT(self):
        s=self.path.rsplit("/",1)[1];b=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        for i,c in enumerate(colls):
            if c["slug"]==s: colls[i]=b; open("/tmp/last_put.json","w").write(json.dumps(b)); open("/tmp/puts.jsonl","a").write(json.dumps(b)+"\n"); return self.j(b)
        self.j({},404)
    def do_DELETE(self):
        sl=self.path.rsplit("/",1)[1]
        for i,c in enumerate(colls):
            if c["slug"]==sl: colls.pop(i); return self.j({})
        self.j({},404)
    def do_POST(self):
        b=json.loads(self.rfile.read(int(self.headers["Content-Length"])));c={"slug":b["name"].lower().replace(" ","-"),"name":b["name"],"items":[]};colls.append(c);self.j(c)
ThreadingHTTPServer(("127.0.0.1",18089),H).serve_forever()

# MeTV-OTA marker
