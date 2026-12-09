// Fast checks of the engine and the DVR helpers, with Node's own test runner (no packages, no browser):
//   node --test tests/*.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../src/engine.js");
const { parseDns, normaliseDvr, sseParser } = require("../src/dvr_io.js");

test("parseDns rejects malformed packets instead of looping", () => {
  const bad = [
    [1, 2, 3], // shorter than a header
    [0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 5, 97, 98], // a label running past the end
    [0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0xc0, 12], // a name pointing at itself
  ];
  for (const b of bad) assert.throws(() => parseDns(Buffer.from(b)), /malformed/);
});

test("parseDns reads a PTR answer", () => {
  const label = s => [s.length, ...Buffer.from(s)];
  const name = ["_channels_dvr", "_tcp", "local"].flatMap(label).concat(0);
  const target = ["box", "local"].flatMap(label).concat(0);
  const pkt = [0, 0, 0x84, 0, 0, 0, 0, 1, 0, 0, 0, 0, ...name, 0, 12, 0, 1, 0, 0, 0, 120, 0, target.length, ...target];
  const [r] = parseDns(Buffer.from(pkt));
  assert.equal(r.name, "_channels_dvr._tcp.local");
  assert.equal(r.type, 12);
  assert.equal(r.data, "box.local");
});

test("normaliseDvr", () => {
  const cases = {
    "192.168.1.50": "http://192.168.1.50:8089",
    "192.168.1.50:8089": "http://192.168.1.50:8089",
    "http://192.168.1.50/admin": "http://192.168.1.50:8089",
    "http://dvr.lan:9000/": "http://dvr.lan:9000",
    "http://dvr.lan:80": "http://dvr.lan",
    "https://dvr.example.com": "https://dvr.example.com",
    "https://dvr.example.com:443": "https://dvr.example.com",
    "::1": "http://[::1]:8089",
    "[::1]:8089": "http://[::1]:8089",
    "fe80::1/admin": "http://[fe80::1]:8089",
    "host.containers.internal": "http://host.containers.internal:8089",
  };
  for (const [input, want] of Object.entries(cases)) assert.equal(normaliseDvr(input), want, input);
});

test("one bad /pattern/ doesn't disable or corrupt the rest of a rule", () => {
  const rx = E.compileTerms("word", ["espn", "/espn(/", "/[broken/", "fox sports"]);
  assert.ok(rx.test("ESPN2") && rx.test("FOX SPORTS 1"));
  assert.ok(!rx.test("HBO")); // unclosed "[" must not swallow (?![a-z]) into a catch-all character class
  assert.equal(E.badTerm("word", "/espn(/"), true);
  assert.equal(E.badTerm("word", "/[broken/"), true);
  assert.equal(E.badTerm("word", "espn"), false);
});

test("a blank condition matches nothing", () => {
  const c = { name: "CNN", number: "100", callsign: "", m3uGroup: "News", m3uGenres: "", categories: ["News"], raw: {}, guide: null };
  for (const f of ["name", "playlist", "category", "affiliate", "guide", "number"]) assert.equal(!!E.COND_FIELDS[f][1](c, "", ""), false, f);
  assert.equal(E.COND_FIELDS.name[1](c, "cnn"), true);
  assert.equal(E.COND_FIELDS.number[1](c, "50", "150"), true);
  assert.equal(E.COND_FIELDS.number[1](c, "50", ""), true);
  assert.equal(E.COND_FIELDS.number[1](c, "", "50"), false);
});

test("XMLTV times use their offset (a programme across the clock change is an hour)", () => {
  const xml = `<tv><channel id="a"><display-name>A</display-name></channel>
    <programme channel="a" start="20261101013000 -0400" stop="20261101013000 -0500"><title lang="ES">x</title><category>News</category></programme></tv>`;
  const [p] = E.profilesFromXmltv(xml);
  assert.equal(p.total, 3600);
  assert.deepEqual(Object.keys(p.langs), ["es"]); // language codes are lower-cased
});

test("stationTable: guide logos from every lineup, local only from antenna ones", () => {
  const t = E.stationTable({
    "USA-OTA1": { 1: { callSign: "WFNKDT", affiliateCallSign: "CBS", preferredImage: { uri: "u1" } } },
    "X-TVE": { 2: { callSign: "DISNHD", preferredImage: { uri: "u2" } }, 1: { preferredImage: { uri: "other" } } },
  });
  assert.deepEqual([t[1].ota, t[1].aff, t[1].logo], [true, "CBS", "u1"]);
  assert.deepEqual([!!t[2].ota, t[2].logo], [false, "u2"]);
});

test("parseM3u reads attributes and the stream address", () => {
  const [e] = E.parseM3u('#EXTM3U\n#EXTINF:-1 tvg-id="cnn" tvg-chno="100" group-title="News",CNN\nhttp://x/cnn.m3u8\n');
  assert.equal(e.tvgId, "cnn");
  assert.equal(e.group, "News");
  assert.equal(e.name, "CNN");
});

test("summarize counts new live events separately", () => {
  const lg = { new: [{ name: "A", why: "rules" }, { name: "Game", why: "event source" }], gone: [{ name: "Old" }], removed: [], saved: [], skipped: [] };
  assert.equal(E.summarize(lg), "1 new channel; events: 1 added, 1 ended");
});

test("a name-only duplicate needs the guides to agree", () => {
  const ch = (uid, dev, name, airs) => ({ uid, deviceId: dev, name, number: uid, raw: {}, hdhr: false, hd: true, missing: false, guide: airs && { total: 3600, cats: {}, langs: {}, airs } });
  const same = [[1000, "bob ross"], [2800, "bob ross"]], other = [[1000, "news"], [2800, "weather"]];
  const sets = chs => E.analyzeDups(new Map(chs.map(c => [c.uid, c])), [], {}).sets.length;
  assert.equal(sets([ch("a", "A", "Bob Ross", same), ch("b", "B", "Bob Ross", same)]), 1, "same programmes: duplicates");
  assert.equal(sets([ch("a", "A", "Bob Ross", same), ch("b", "B", "Bob Ross", other)]), 0, "different programmes: not duplicates");
  assert.equal(sets([ch("a", "A", "Bob Ross", same), ch("b", "B", "Bob Ross", null)]), 1, "no guide for one: still a (weak) match");
});

test("a source's own channel ID in the station field isn't a Gracenote ID", () => {
  const ch = (uid, dev, station) => ({ uid, deviceId: dev, name: "FOX Weather", number: uid, raw: { Station: station }, hdhr: false, hd: true, missing: false, guide: null });
  const sets = chs => E.analyzeDups(new Map(chs.map(c => [c.uid, c])), [], {}).sets.length;
  assert.equal(E.gnId({ raw: { Station: "pluto.5f21ea08" } }), "");
  assert.equal(E.gnId({ raw: { Station: "121307" } }), "121307");
  assert.equal(sets([ch("a", "A", "121307"), ch("b", "B", "pluto.5f21ea08")]), 1, "Pluto's ID doesn't block a name match");
  assert.equal(sets([ch("a", "A", "121307"), ch("b", "B", "999")]), 0, "two real, different station IDs still never merge");
});

test("unsortedIndex: start, after a group, or the end", () => {
  const L = { groups: [{ id: "a" }, { id: "b" }, { id: "c" }] };
  assert.equal(E.unsortedIndex(L), 3);
  assert.equal(E.unsortedIndex({ ...L, unsortedPlace: "start" }), 0);
  assert.equal(E.unsortedIndex({ ...L, unsortedPlace: "a" }), 1);
  assert.equal(E.unsortedIndex({ ...L, unsortedPlace: "gone" }), 3, "its group was deleted: the end");
  assert.equal(E.unsortedIndex({ ...L, unsortedFirst: true }), 0, "the older setting still works");
});

test("an update reports channels that are back on the DVR", async () => {
  const chans = [{ ID: "1", GuideNumber: "101", GuideName: "One" }, { ID: "2", GuideNumber: "102", GuideName: "Two" }];
  let live = chans;
  const io = {
    json: async p => p === "/devices" ? [{ DeviceID: "A", FriendlyName: "Source A" }]
      : p.startsWith("/devices/A/channels") ? live : p.startsWith("/dvr/collections") ? [] : {},
    send: async () => ({}), m3u: async () => ({ entries: [], origin: null, notes: [] }), stations: async () => ({}),
    guide: async () => ({ profiles: [] }), log: () => {}, progress: () => {},
  };
  let L = { groups: [], members: { __unsorted: [], __excluded: [] }, known: [] };
  const hooks = { locked: f => f(), revNow: async () => L.rev || 0, commit: async x => { L = x; } };
  await E.runUpdate(io, L, hooks); // takes the snapshot
  live = [chans[0]];
  const gone = await E.runUpdate(io, L, hooks);
  assert.equal(gone.removed.length, 1);
  live = chans;
  const back = await E.runUpdate(io, L, hooks);
  assert.deepEqual(back.back.map(x => x.name), ["Two"]);
  assert.match(back.summary, /1 back on the DVR/);
});

test("a known network is filed by its name; the guide decides alone only when one kind clearly dominates", () => {
  assert.equal(E.chanName("TNT HD"), "tnt");
  assert.equal(E.chanName("A&E (East)"), "a e");
  assert.equal(E.chanName("E!"), "e");
  const L = E.seedLayoutRules(E.newLayout()), rules = new E.Rules(L);
  const gname = gid => L.groups.find(g => g.id === gid).name;
  const ch = (name, cats) => ({ uid: "T|" + name, deviceId: "TVE-X", name, callsign: "", number: "1", raw: {}, hdhr: false,
    guide: { total: 100, cats, langs: {}, airs: [] } });
  const where = c => { const r = rules.guess(c); return r && (r[0].gid ? gname(r[0].gid) : r[0].name); };
  assert.equal(where(ch("TBS", { Movie: 45, Sitcom: 30, Sports: 25 })), "Entertainment"); // a movie night doesn't make it a movie channel
  assert.equal(where(ch("TCM", { Sitcom: 60 })), "Movies");
  assert.equal(where(ch("Some Channel", { Movie: 60, Sitcom: 40 })), "Movies"); // clear majority: the guide decides
  assert.equal(where(ch("Daily News Now", { Sports: 40, Sitcom: 30, Documentary: 30 })), "News"); // mixed: the name first
  assert.equal(where(ch("Zzz", { Sports: 45, Cooking: 30, Documentary: 25 })), "Sports"); // nothing else: the guide's largest
});

test("default rules added later reach an existing layout once", () => {
  const L = E.seedLayoutRules(E.newLayout());
  const old = { ...L, rules: L.rules.filter(r => r.kind !== "channel") };
  delete old.seedsSeen;
  E.seedLayoutRules(old);
  assert.ok(old.rules.some(r => r.kind === "channel"));
  old.rules = old.rules.filter(r => r.default !== "channel:Movies"); // you delete one
  E.seedLayoutRules(old);
  assert.ok(!old.rules.some(r => r.default === "channel:Movies"));
});

test("a copy set aside as a duplicate comes back when the kept copy is gone", async () => {
  const devs = [{ DeviceID: "M3U-A", FriendlyName: "A" }, { DeviceID: "M3U-B", FriendlyName: "B" }];
  const chA = [{ ID: "a1", GuideNumber: "1", GuideName: "CNN Originals" }], chB = [{ ID: "b1", GuideNumber: "2", GuideName: "CNN Originals" }];
  let showA = true;
  const io = {
    json: async p => p === "/devices" ? devs : p.startsWith("/devices/M3U-A/channels") ? (showA ? chA : []) : p.startsWith("/devices/M3U-B/channels") ? chB
      : p.startsWith("/dvr/collections") ? [] : p === "/settings" ? { "device.priority.M3U-A": "10", "device.priority.M3U-B": "5" } : {},
    send: async () => ({}), m3u: async () => ({ entries: [], origin: null, notes: [] }), stations: async () => ({}),
    guide: async () => ({ profiles: [] }), log: () => {}, progress: () => {},
  };
  let L = { ...E.seedLayoutRules(E.newLayout()), known: [], members: { __unsorted: [], __excluded: [] } };
  const hooks = { locked: f => f(), revNow: async () => L.rev || 0, commit: async x => { L = x; } };
  await E.runUpdate(io, L, hooks); // snapshot
  L.members.__excluded = ["M3U-B|b1"]; L.members.__unsorted = L.members.__unsorted.filter(u => u !== "M3U-B|b1");
  L.dupMoved = { "M3U-B|b1": "M3U-A|a1" };
  chA[0].Hidden = true; // the kept copy is hidden in Channels
  await E.runUpdate(io, L, hooks);
  assert.ok(!L.members.__excluded.includes("M3U-B|b1"), "back in the lineup");
  assert.ok(!(L.dupMoved || {})["M3U-B|b1"]);
  assert.ok((L.pendingNew || []).includes("M3U-B|b1"), "flagged for review");
});

test("rule conditions: ways of matching text, and not", () => {
  const m = (how, v, t) => E.textMatcher(how, v)(t);
  assert.equal(m("contains", "fx", "FXX"), true);
  assert.equal(m("word", "FX", "FXX"), false);
  assert.equal(m("word", "FX", "FX HD"), true);
  assert.equal(m("word", "a&e", "A&E HD"), true);
  assert.equal(m("starts", "espn", "ESPN2"), true);
  assert.equal(m("exact", "cnn", "  CNN "), true);
  assert.equal(m("exact", "cnn", "CNN International"), false);
  assert.equal(m("exact", "fox  sports 1", "Fox Sports 1"), true, "runs of spaces count as one");
  assert.equal(m("wildcard", "ESPN*", "ESPN News"), true);
  assert.equal(m("wildcard", "ESPN*", "Watch ESPN"), false, "a pattern matches the whole text");
  assert.equal(m("wildcard", "*sports*", "Fox Sports 1"), true);
  assert.equal(m("wildcard", "fox ?", "FOX 5"), true);
  assert.equal(m("wildcard", "c.n", "CNN"), false, "a dot is just a dot");
  assert.equal(m("regex", "^espn\\d?$", "ESPN2"), true);
  assert.equal(E.textMatcher("regex", "(["), null, "a broken regex matches nothing");
  assert.equal(E.textMatcher("contains", "  "), null);

  const espnDep = { name: "ESPN Deportes", callsign: "ESPNDEP", m3uGroup: "Sports", categories: [] };
  const espn = { name: "ESPN", callsign: "ESPN", categories: [] };
  const rule = { kind: "custom", group: "g", when: "all",
    conds: [{ field: "name", how: "starts", value: "ESPN" }, { field: "name", how: "word", value: "Deportes", not: true }] };
  const ok = c => rule.conds.every(cd => E.condMatches(c, cd));
  assert.equal(ok(espn), true);
  assert.equal(ok(espnDep), false);
  assert.equal(E.condMatches(espn, { field: "name", value: "", not: true }), false, "a blank condition matches nothing, not or not");
  assert.equal(E.condMatches(espn, { field: "name", how: "exact", value: "espn" }), true, "name or call sign, each whole");
  assert.equal(E.condMatches(espnDep, { field: "name", how: "exact", value: "espndep" }), true);
  assert.equal(E.condMatches(espn, { field: "name", value: "esp" }), true, "old rules (no how) still mean contains");
  assert.equal(E.condText({ field: "name", how: "word", value: "Deportes", not: true }), "name doesn't have the word “Deportes”");
  assert.equal(E.condText({ field: "name", value: "4K" }), "name contains “4K”");
});

test("DVR event stream: odd and broken input", () => {
  const all = (...chunks) => { const p = sseParser(200); return chunks.flatMap(c => p(c)); };
  // Channels DVR itself sends each event as a bare JSON line, no data: prefix
  assert.deepEqual(all('{"Type":"hello", "Version":"2026.10.24.0621"}\n{"Type":"devices.upd', 'ated"}\n'), [{ Type: "hello", Version: "2026.10.24.0621" }, { Type: "devices.updated" }]);
  const ev = t => ({ Type: t });
  assert.deepEqual(all('data: {"Type":"a"}\n\n'), [ev("a")]);
  assert.deepEqual(all('data: {"Type":"a"}\r\n\r\n'), [ev("a")], "CRLF");
  assert.deepEqual(all('data: {"Type":"a"}\r\r', 'data: {"Type":"b"}\r\r'), [ev("a")], "bare CR (a trailing \\r waits for the next chunk)");
  assert.deepEqual(all('data: {"Type":"a"}\r\rdata: {"Type":"b"}\r\r', ': ping\n'), [ev("a"), ev("b")], "bare CR throughout");
  assert.deepEqual(all('data: {"Type":"a"}\r', '\n\r\n'), [ev("a")], "CRLF split between chunks");
  assert.deepEqual(all('da', 'ta: {"Ty', 'pe":"a"}\n', '\n'), [ev("a")], "split anywhere");
  assert.deepEqual(all('data: {"Type":\ndata: "a"}\n\n'), [ev("a")], "one message over two data: lines");
  assert.deepEqual(all('data: {"Type":"a"}\ndata: {"Type":"b"}\n'), [ev("a")], "one object per line, no blank lines: each taken as the next starts");
  assert.deepEqual(all(': ping\n\nevent: x\nid: 3\nretry: 10\ndata: {"Type":"a"}\n\n'), [ev("a")], "comments and other fields skipped");
  assert.deepEqual(all('data: not json\n\ndata: [1,2]\n\ndata: null\n\ndata: {broken\n\ndata: {"Type":"a"}\n\n'), [ev("a")], "non-objects dropped");
  assert.deepEqual(all('data:{"Type":"a"}\n\n'), [ev("a")], "no space after the colon");
  assert.deepEqual(all("x".repeat(500), '\ndata: {"Type":"a"}\n\n'), [ev("a")], "a huge line without an end is dropped, and the stream carries on");
  assert.deepEqual(all('data: ' + '{"Type":"' + "y".repeat(300) + '"}\n\n', 'data: {"Type":"a"}\n\n'), [ev("a")], "an over-long message is dropped");
  assert.deepEqual(all('data: {"Type":"café 📡"}\n\n'), [ev("café 📡")], "unicode");
});

test("odd channel IDs and names survive a full update", async () => {
  const devs = [{ DeviceID: "M3U-Odd", FriendlyName: "Odd <b>Source</b>", Provider: "m3u" }, { DeviceID: "TVE-X", FriendlyName: "TVE" }];
  const odd = [
    { ID: "a|b|c", GuideNumber: "1", GuideName: "Pipe | In | Id" },
    { ID: "with space/and slash", GuideNumber: "2", GuideName: "Slash/Space" },
    { ID: "ünï©ødé-📺", GuideNumber: "3", GuideName: "Café Ñoño 📺" },
    { ID: "x".repeat(500), GuideNumber: "4", GuideName: "L".repeat(300) },
    { ID: 12345, GuideNumber: 5, GuideName: "Numeric ID" },
    { ID: null, GuideNumber: "6", GuideName: "No ID" },
    { ID: "", GuideNumber: "7", GuideName: "Empty ID" },
    { ID: "dup", GuideNumber: "8", GuideName: "Dup One" },
    { ID: "dup", GuideNumber: "9", GuideName: "Dup Two" },
    { ID: "xss", GuideNumber: "10", GuideName: '<img src=x onerror="alert(1)">' },
    { ID: "q", GuideNumber: "11", GuideName: `He said "hi" & 'bye' \\ ` },
    { ID: "blank", GuideNumber: "12", GuideName: "" },
    { ID: "num", GuideNumber: "13", GuideName: "123" },
    { ID: "nul", GuideNumber: "14", GuideName: null, CallSign: null },
    { ID: "ctl", GuideNumber: "15", GuideName: "Tab\there\nnewline\u0000nul" },
    { ID: "__proto__", GuideNumber: "16", GuideName: "Proto" },
    { ID: "constructor", GuideNumber: "17", GuideName: "toString" },
  ];
  const tve = [{ ID: "cnn", GuideNumber: "200", GuideName: "CNN" }];
  const io = {
    json: async p => p === "/devices" ? devs : p.startsWith("/devices/M3U-Odd/channels") ? odd : p.startsWith("/devices/TVE-X/channels") ? tve
      : p.startsWith("/dvr/collections") ? [] : p === "/settings" ? {} : {},
    text: async () => { throw new Error("no playlist"); },
    send: async () => ({}), m3u: async () => ({ entries: [], origin: null, notes: [] }), stations: async () => ({}),
    guide: async () => ({ profiles: [] }), log: () => {}, progress: () => {},
  };
  let L = { ...E.seedLayoutRules(E.newLayout()), known: [], members: { __unsorted: [], __excluded: [] } };
  const hooks = { locked: f => f(), revNow: async () => L.rev || 0, commit: async x => { L = x; } };
  await E.runUpdate(io, L, hooks);
  await E.runUpdate(io, L, hooks); // again: nothing moves, nothing doubles
  const placed = Object.values(L.members).flat();
  const uids = new Set(placed);
  assert.equal(placed.length, uids.size, "no channel is listed twice");
  for (const c of odd) {
    const id = c.ID !== null && c.ID !== undefined ? c.ID : c.GuideNumber;
    assert.ok(uids.has(`M3U-Odd|${id}`), `placed: ${String(id).slice(0, 30)}`);
  }
  assert.ok(uids.has("TVE-X|cnn"));
  assert.ok(Object.getPrototypeOf(L.members) === Object.prototype, "a channel named __proto__ doesn't change the layout object");
});

test("odd playlists parse without losing channels", () => {
  const m3u = [
    "﻿#EXTM3U",
    '#EXTINF:-1 tvg-id="a" tvg-name="Comma, In Name" group-title="News",Comma, In Name',
    "http://x/1",
    '#extinf:-1 tvg-id="b",lower case tag',
    "http://x/2",
    '#EXTINF:-1 tvg-id="c" tvg-name="Only Tvg Name"',
    "http://x/3",
    "#EXTINF:-1 tvg-id='single' group-title='Sports',Single Quotes",
    "http://x/4",
    '#EXTINF:-1 tvg-id="d" group-title="",',
    "http://x/5",
    '#EXTINF:-1 tvg-id="e" tvc-guide-genres="Sports;News" tvg-chno="5.1",Name "with" quotes',
    "http://x/6",
    "#EXTINF:-1,",
    "http://x/7",
  ].join("\r\n");
  const out = E.parseM3u(m3u);
  assert.equal(out.length, 7);
  assert.equal(out[0].name, "Comma, In Name");
  assert.equal(out[0].group, "News");
  assert.equal(out[1].id, "b");
  assert.equal(out[2].name, "Only Tvg Name");
  assert.equal(out[3].id, "single", "single-quoted attributes");
  assert.equal(out[3].group, "Sports");
  assert.equal(out[4].name, "");
  assert.equal(out[5].number, "5.1");
  assert.equal(out[5].name, 'Name "with" quotes');
  assert.doesNotThrow(() => E.parseM3u(null));
  assert.doesNotThrow(() => E.parseM3u("#EXTINF:" + "-1 a=\"".repeat(5000)));
});
