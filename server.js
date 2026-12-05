#!/usr/bin/env node
// Channels Lineup server: serves the page, forwards the page's requests to the Channels DVR, keeps your layout
// and settings in DATA_DIR, and runs the scheduled update (the same engine the page uses: src/engine.js).
//
//   node server.js [DVR_ADDRESS] [--port 8189] [--host 127.0.0.1] [--no-browser]
//
// DVR_ADDRESS (or CHANNELS_DVR) is optional: without it the page asks for the address. Node 20 or newer, no packages.
"use strict";
const http = require("node:http"), fs = require("node:fs"), fsp = require("node:fs/promises"), path = require("node:path");
const os = require("node:os"), dgram = require("node:dgram"), dns = require("node:dns").promises, { execFileSync, spawn } = require("node:child_process");
const E = require("./src/engine.js");
const { DvrNotSetUp, bareAddr, normaliseDvr, why, errCode, request, dvrIo, reachDetail, parseDns, sseParser } = require("./src/dvr_io.js");

const HERE = __dirname;
const APP_VERSION = require("./package.json").version;
// A setting from the environment. Earlier versions used LINEUP_ / SORTER_ prefixes; those still work.
const env = name => { for (const n of [name, "LINEUP_" + name, "SORTER_" + name]) if (process.env[n]) return process.env[n]; return null; };

// ---------------------------------------------------------------- command line
const args = process.argv.slice(2), opt = { port: Number(env("PORT") || 8189), host: env("HOST") || "127.0.0.1", noBrowser: !!env("NO_BROWSER"), dvr: null };
for (let i = 0; i < args.length; i++) {
  const a = args[i];
  if (a === "--port") opt.port = Number(args[++i]);
  else if (a === "--host") opt.host = args[++i];
  else if (a === "--no-browser") opt.noBrowser = true;
  else if (a === "-h" || a === "--help") {
    console.log("Usage: node server.js [DVR_ADDRESS] [--port 8189] [--host 127.0.0.1] [--no-browser]\n" +
      "  DVR_ADDRESS  e.g. 192.168.1.50:8089 (default: $CHANNELS_DVR; if neither is given, the page asks for it.\n" +
      "               An address chosen in the app's Settings wins)\n  --host 0.0.0.0  to open the page from other devices (Docker sets this)");
    process.exit(0);
  } else if (!a.startsWith("-")) opt.dvr = a;
}

// ---------------------------------------------------------------- files (DATA_DIR; /data, a volume, in Docker)
const DATA_DIR = env("DATA_DIR") || HERE;
fs.mkdirSync(DATA_DIR, { recursive: true });
const LAYOUT_FILE = path.join(DATA_DIR, "channels_layout.json"), STATE_FILE = path.join(DATA_DIR, "lineup_state.json");
const BACKUP_DIR = path.join(DATA_DIR, "backups"), BACKUPS_KEPT = 10;
const readJson = f => { try { return JSON.parse(fs.readFileSync(f, "utf8")); } catch { return null; } };
// Write whole, then rename into place; each write has its own temporary file, so two at once can't trip over it
const writeJson = (f, x, indent) => {
  const tmp = `${f}.${process.pid}.${Math.random().toString(36).slice(2)}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(x, null, indent)); fs.renameSync(tmp, f);
};
const readLayout = () => readJson(LAYOUT_FILE);
const readState = () => readJson(STATE_FILE) || {};
const writeState = st => writeJson(STATE_FILE, st, 1);
// Write the layout, bumping its revision (caller holds the layout lock)
function writeLayout(lay) { lay.rev = Number((readLayout() || {}).rev || 0) + 1; writeJson(LAYOUT_FILE, lay); return lay.rev; }
// One writer at a time: page saves, state writes, scheduled updates and Start over take turns
let lockChain = Promise.resolve(), resetGen = 0;
function locked(fn) { const run = lockChain.then(fn, fn); lockChain = run.catch(() => {}); return run; }

const backupFile = slug => path.join(BACKUP_DIR, slug.replace(/[^A-Za-z0-9_.-]/g, "_") + ".json");
const readBackups = slug => readJson(backupFile(slug)) || [];
// Keep what a collection held before it's overwritten (newest first, the last few per collection)
function backupCollection(slug, name, items) {
  items = (items || []).map(E.jstr);
  const old = readBackups(slug);
  if (old.length && JSON.stringify(old[0].items) === JSON.stringify(items)) return;
  fs.mkdirSync(BACKUP_DIR, { recursive: true });
  writeJson(backupFile(slug), [{ at: Date.now() / 1000, name, items }, ...old].slice(0, BACKUPS_KEPT));
}

// ---------------------------------------------------------------- log
const stamp = () => new Date().toISOString().replace("T", " ").replace(/\.\d+Z$/, "");
const log = msg => console.log(`${stamp()} ${msg}`);
const warn = msg => console.error(`${stamp()} ${msg}`);

// ---------------------------------------------------------------- which DVR
const given = (opt.dvr || "").trim(), fromEnv = (process.env.CHANNELS_DVR || "").trim();
const S = {
  dvrDefault: given || fromEnv ? normaliseDvr(given || fromEnv) : "",
  dvrDefaultFrom: given ? "command line" : fromEnv ? "CHANNELS_DVR" : "",
  dvr: "", imgError: "", running: null, started: Date.now() / 1000,
};
S.dvr = readState().dvr ? normaliseDvr(readState().dvr) : S.dvrDefault;
// Before a collection on the DVR is overwritten (by the page or an update), keep a copy of what it held
async function beforePut(slug, body) {
  try {
    const cur = await (await request(S.dvr + `/dvr/collections/channels/${E.quote(slug)}`, { accept: "application/json" })).json();
    const before = (cur.items || []).map(E.jstr);
    if (before.length && JSON.stringify(before) !== JSON.stringify((body.items || []).map(E.jstr))) backupCollection(slug, cur.name || slug, before);
  } catch (e) { warn(`Couldn't back up collection ${slug} before saving: ${why(e)}`); }
}
const io = dvrIo(() => S.dvr, { beforePut, log });

// The container this runs in, if any, and the name it gives the machine it runs on (only if that name works here)
const container = fs.existsSync("/run/.containerenv") ? "podman" : fs.existsSync("/.dockerenv") ? "docker" : "";
let hostAlias = "";
(async () => {
  for (const name of container ? ["host.containers.internal", "host.docker.internal"] : []) {
    try { await dns.lookup(name); hostAlias = name; break; } catch { /* not here */ }
  }
})();

// ---------------------------------------------------------------- what's running
let buildCache = null;
function buildInfo() {
  if (buildCache) return buildCache;
  const b = { ref: process.env.LINEUP_BUILD_REF, commit: process.env.LINEUP_BUILD_COMMIT, built: process.env.LINEUP_BUILD_BUILT };
  if (b.commit) return (buildCache = { version: APP_VERSION, ref: b.ref || null, commit: b.commit, built: b.built || null, from: "Docker image" });
  if (fs.existsSync(path.join(HERE, ".git"))) {
    const git = (...a) => { try { return execFileSync("git", ["-C", HERE, ...a], { encoding: "utf8", timeout: 5000, stdio: ["ignore", "pipe", "ignore"] }).trim() || null; } catch { return null; } };
    const commit = git("rev-parse", "HEAD");
    if (commit) {
      const dirty = !!git("status", "--porcelain", "--untracked-files=no");
      return (buildCache = { version: APP_VERSION, ref: git("describe", "--tags", "--exact-match") || git("rev-parse", "--abbrev-ref", "HEAD"), commit,
        built: git("log", "-1", "--format=%cI"), from: "git checkout" + (dirty ? " (with local changes)" : "") });
    }
  }
  return (buildCache = { version: APP_VERSION, ref: null, commit: null, built: null, from: "files" });
}

// A snapshot for diagnostics (read at most once a minute). Playlists and station details get 3 s: a slow playlist
// server mustn't hold up a bug report (the read times say so instead).
let diagSnap = { at: 0, snap: null };
async function snapshot(maxAge = 60) {
  if (!diagSnap.snap || Date.now() / 1000 - diagSnap.at > maxAge) {
    const snap = await new E.Snapshot(io).load(readLayout(), { deferExtras: true });
    snap.extras.catch(() => {});
    diagSnap = { at: Date.now() / 1000, snap };
  }
  await Promise.race([diagSnap.snap.extras, new Promise(r => setTimeout(r, 3000))]);
  return diagSnap.snap;
}
// A summary for bug reports: versions, source types and counts, layout shape, recent updates, problems.
// Leaves out addresses, source names and channel names, so it's safe to paste publicly.
async function diagnostics() {
  const b = buildInfo(), out = [`Channels Lineup ${APP_VERSION}${b.ref ? " · " + b.ref : ""}${b.commit ? " @ " + b.commit.slice(0, 7) : ""} (${b.from}) · Node ${process.versions.node} · ${os.platform()} ${os.arch()}${container ? " · " + (container === "podman" ? "Podman" : "Docker") : ""}`];
  try {
    if (!S.dvr) throw new Error("no Channels DVR set yet");
    const snap = await snapshot(), lay = readLayout() || {};
    const lu = new E.Lineup(snap, lay.groups ? JSON.parse(JSON.stringify(lay)) : null).attach();
    const kind = d => E.isHdhr(d) ? "antenna (HDHomeRun)" : E.isM3u(d) ? "M3U playlist" : (d.DeviceID || "?").split("-")[0] + " (" + (d.Provider || "other") + ")";
    out.push("Sources (priority order):");
    snap.devices.forEach((d, i) => {
      const n = [...snap.ch.values()].filter(c => c.deviceId === d.DeviceID).length;
      const flags = [["offline", d.DeviceID in snap.offline], ["dynamic", d.DeviceID in (lay.dynamicSources || {})], ["excluded", (lay.excludedSources || []).includes(d.DeviceID)]].filter(f => f[1]).map(f => f[0]);
      out.push(`  ${i + 1}. ${kind(d)}: ${n} channels${flags.length ? " · " + flags.join(", ") : ""}`);
    });
    const L = lu.L, rules = L.rules || [];
    lu.markDups();
    out.push(`Channels: ${snap.ch.size} visible, ${snap.hiddenUids.size} hidden, ${lu.missing.size} missing · ${new Set(lu.dupSet.values()).size} duplicate sets · ${[...snap.ch.values()].filter(c => c.stackOf).length} stacked copies`);
    out.push(`Layout: ${L.groups.length} groups · rules: ${rules.filter(r => r.default && !r.edited).length} default, ${rules.filter(r => r.edited).length} edited defaults, ${rules.filter(r => !r.default).length} your own · ` +
      `${((L.members || {}).__unsorted || []).length} in Unsorted · stack mode ${L.stackBy || (snap.stackFound || {}).value || "number"} · auto-file new ${L.autoNew !== false ? "on" : "off"} · unsaved changes ${L.unsaved ? "yes" : "no"}`);
    const del = L.groups.filter(g => g.collState === "deleted").length;
    out.push(`Collections managed: ${L.collection ? 1 : 0} main, ${L.groups.filter(g => (g.saveTo || "main") !== "main").length} separate${del ? ` · ${del} deleted in Channels` : ""}`);
    const g = snap.guideInfo || {};
    out.push(`Guide data: ${snap.guideLoaded ? "loaded, " + g.withListings + " channels with listings" : "not loaded yet"}${(g.notes || []).length ? " · notes: " + g.notes.join("; ").slice(0, 300) : ""}`);
    if (snap.m3uMisses.length) out.push(`Playlists that couldn't be read: ${snap.m3uMisses.length}`);
    const t = snap.timing || {}, sec = ms => ms == null ? "still reading" : (ms / 1000).toFixed(1) + " s";
    out.push(`Read times (this server): channels ${sec(t.channels)} · playlists ${sec(t.playlists)} · station details ${sec(t.stations)}`);
    if (S.imgError) out.push(`Logo problem: ${(S.imgErrorPublic || "a logo server").slice(0, 200)}`);
    if (eventStats().size) out.push("DVR events (kind: arrived · updates started · updates that found a change):\n"
      + [...eventStats()].sort((a, b) => b[1].n - a[1].n).slice(0, 40).map(([k, e]) => `  ${k}: ${e.n} · ${e.updates} · ${e.changed}`).join("\n"));
  } catch (e) { out.push(S.dvr ? `(couldn't read the DVR: ${why(e)})` : `(${e.message})`); }
  const sch = scheduleStatus();
  out.push(`Automatic updates: ${sch.every ? `every ${sch.every} min` : "off"} (${sch.everyFrom})`);
  for (const r of (sch.history || []).slice(0, 8))
    out.push(`  ${new Date((r.finished || 0) * 1000).toISOString().slice(0, 16).replace("T", " ")} UTC ${r.trigger}: ${r.status}: ${r.summary}` + (r.skipped || []).map(x => `\n      not saved: ${x}`).join(""));
  return out.join("\n") + "\n";
}

// ---------------------------------------------------------------- scheduled update
// The DVR's event stream starts an update soon after its channels change, so the schedule is only a safety net
// (an event missed while this app was down, say): once a day, plus a check shortly after the app starts
const DEFAULT_EVERY = 1440;
let envEvery = null;
if (env("UPDATE_EVERY") !== null) { try { envEvery = E.parseEvery(env("UPDATE_EVERY")); } catch (e) { warn(`Warning: ${e.message}; using ${DEFAULT_EVERY} minutes.`); } }
function every() {
  const st = readState();
  if (st.every !== undefined && st.every !== null) return [Number(st.every), "app"];
  if (envEvery !== null) return [envEvery, "env"];
  return [DEFAULT_EVERY, "default"];
}
function nextAt() {
  const [ev] = every();
  if (!ev) return null;
  const last = ((readState().history || [])[0] || {}).finished;
  const base = last && last > S.started ? last : S.started - ev * 60 + 120; // first check 2 min after start
  return base + ev * 60;
}
function scheduleStatus() {
  const st = readState(), [ev, src] = every();
  return { every: ev, everyFrom: src, next: S.dvr ? nextAt() : null, running: S.running, history: (st.history || []).slice(0, 20), now: Date.now() / 1000, rev: (readLayout() || {}).rev || 0 };
}
// One update (scheduled, Update Now, or a DVR change): null if one is already running
async function runUpdate(trigger) {
  if (!S.dvr) return { status: "skipped", summary: "No Channels DVR set yet.", trigger };
  if (S.running) return null;
  if (trigger === "manual" && events.timer) { clearTimeout(events.timer); events.timer = null; events.at = 0; events.pending.clear(); }
  S.running = { trigger, started: Date.now() / 1000 };
  const t0 = Date.now() / 1000, gen = resetGen;
  let rec;
  try {
    try {
      rec = await E.runUpdate(io, readLayout(), { locked, revNow: async () => (readLayout() || {}).rev || 0, commit: async L => writeLayout(L) });
    } catch (e) { rec = { status: "error", summary: why(e).slice(0, 300) }; }
    rec = { ...rec, trigger, started: t0, finished: Date.now() / 1000 };
    await locked(async () => { // with the lock, and skip if Start over ran while this update was in flight
      if (gen !== resetGen) return;
      const st = readState();
      st.history = [rec, ...(st.history || [])].slice(0, 50);
      writeState(st);
    });
  } finally { S.running = null; }
  log(`Update (${trigger}): ${rec.status}: ${rec.summary}`);
  pageEvent({ type: "update", status: rec.status, summary: rec.summary, trigger, rev: (readLayout() || {}).rev || 0 });
  return rec;
}
setInterval(() => { const n = nextAt(); if (n && S.dvr && Date.now() / 1000 >= n) runUpdate("schedule"); }, 15000).unref();

// ---------------------------------------------------------------- the DVR's event feed
// Channels DVR sends events on /dvr/events/subscribe as they happen. Activity, job and listings events are ignored;
// anything else (sources added, removed or changed…) brings an update forward, at most once every few minutes. Each kind of event is
// logged the first time it's seen, so you can tell which ones your DVR sends.
const events = { seen: new Set(), abort: null, timer: null, lastRun: 0, dvr: "", pending: new Set(), stats: null };
// Per kind of event: how many arrived, how many updates they brought on, and how many of those found a change.
// Kept in the state file (eventStats), so a few days of it show which kinds matter on this DVR.
function eventStats() {
  if (!events.stats) events.stats = new Map(Object.entries(readState().eventStats || {}));
  return events.stats;
}
const EVENT_KINDS_MAX = 200; // kinds kept in the stats; a DVR naming events after ever-new things can't grow it forever
function countEvent(kind, f) {
  const st = eventStats();
  if (!st.has(kind) && st.size >= EVENT_KINDS_MAX) kind = "(other)";
  const e = st.get(kind) || { n: 0, updates: 0, changed: 0 };
  f(e); st.set(kind, e);
}
async function saveEventStats() {
  await locked(async () => { const st = readState(); st.eventStats = Object.fromEntries(eventStats()); writeState(st); });
}
const changedSomething = rec => !!rec && rec.status === "ok" &&
  ["new", "removed", "back", "gone", "saved"].some(k => (rec[k] || []).length);
const EVENT_DELAY = (Number(process.env.EVENT_DELAY_S) || 90) * 1000, EVENT_MIN_GAP = 3 * 60 * 1000;
function onDvrEvent(ev) {
  // Whatever the DVR sends, keep it to one short line (it goes into the log and the stats)
  const clean = v => String(v ?? "").replace(/[\x00-\x1f\x7f]+/g, " ").trim().slice(0, 100);
  const type = clean(ev.Type), name = clean(ev.Name);
  if (!type || type === "hello") return;
  const kind = type + (name && !/^\d|[-_]\d/.test(name) ? ":" + name : "");
  if (!events.seen.has(kind) && events.seen.size < EVENT_KINDS_MAX) { events.seen.add(kind); log(`DVR event (first of its kind): ${kind}${ev.Value ? " · " + clean(ev.Value) : ""}`); }
  countEvent(kind, e => e.n++);
  // Kinds that never change the lineup, from watching a DVR's events (counted above, so this list can be checked):
  // activities (watching, recording), jobs (recording and guide jobs: dozens a minute while busy), programs and
  // guide (listings refreshed). Source changes come as devices.*; anything not listed here still brings an update.
  if (/^(activities|jobs|programs|guide)\./.test(type)) return;
  events.pending.add(kind);
  // the lineup changed (a source added, rescanned…): the cached guide may predate the new channels, so read it afresh
  E.guideCache.clear(); S.stations = null;
  // One update per burst of events, and not more often than EVENT_MIN_GAP: a change that comes sooner is queued
  // for when the gap is up, never dropped
  if (events.timer) return;
  const delay = Math.max(EVENT_DELAY, events.lastRun + EVENT_MIN_GAP - Date.now());
  events.at = Date.now() + delay;
  events.timer = setTimeout(async () => {
    events.timer = null; events.at = 0; events.lastRun = Date.now();
    const kinds = [...events.pending]; events.pending.clear();
    const rec = await runUpdate("dvr change"), changed = changedSomething(rec);
    if (rec) for (const k of kinds) countEvent(k, e => { e.updates++; if (changed) e.changed++; });
    await saveEventStats().catch(() => {});
  }, delay);
  pageEvent({ type: "dvr", event: type, name, at: events.at });
}
async function subscribeEvents() {
  clearTimeout(events.timer); events.timer = null; events.at = 0; events.pending.clear(); // a change queued for the previous DVR (or before Start over) is moot
  if (events.abort) events.abort.abort();
  events.dvr = S.dvr;
  if (!S.dvr) return;
  const ctl = new AbortController(); events.abort = ctl;
  for (let wait = 5; !ctl.signal.aborted; wait = Math.min(wait * 2, 300)) {
    try {
      const r = await fetch(S.dvr + "/dvr/events/subscribe", { headers: { Accept: "text/event-stream" }, signal: ctl.signal });
      if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
      wait = 5;
      const dec = new TextDecoder(), parse = sseParser();
      for await (const chunk of r.body) {
        for (const ev of parse(dec.decode(chunk, { stream: true }))) {
          try { onDvrEvent(ev); } catch (e) { log(`DVR event not handled: ${why(e)}`); }
        }
      }
    } catch (e) { if (ctl.signal.aborted) return; }
    await new Promise(res => setTimeout(res, wait * 1000));
  }
}

// ---------------------------------------------------------------- events for open pages (/local/events)
const pageStreams = new Set();
// A page that vanished (closed laptop, dropped Wi-Fi) may leave a broken socket behind: drop it, never let it throw
function streamWrite(text) {
  for (const res of pageStreams) {
    if (res.destroyed || res.writableEnded) { pageStreams.delete(res); continue; }
    try { res.write(text); } catch { pageStreams.delete(res); }
  }
}
function pageEvent(obj) { streamWrite(`data: ${JSON.stringify(obj)}\n\n`); }
setInterval(() => streamWrite(": keep-alive\n\n"), 25000).unref();

// ---------------------------------------------------------------- finding a DVR (Welcome screen)
// mDNS (Bonjour): Channels DVR advertises _channels_dvr._tcp.local. Multicast doesn't leave a container's bridge
// network, so the host's own addresses are tried too. Every candidate is checked by asking it for /devices.
function mdnsQuery(timeout = 1500) {
  return new Promise(resolve => {
    const found = new Map(); let sock;
    const done = () => { try { sock.close(); } catch { } resolve([...found.values()]); };
    try {
      sock = dgram.createSocket({ type: "udp4", reuseAddr: true });
      const nm = "_channels_dvr._tcp.local".split(".");
      const q = Buffer.concat([Buffer.from([0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0]),
        ...nm.map(p => Buffer.concat([Buffer.from([p.length]), Buffer.from(p)])), Buffer.from([0, 0, 12, 0x80, 1])]); // PTR, unicast reply
      sock.on("message", (msg, rinfo) => {
        try {
          const recs = parseDns(msg), srv = recs.find(r => r.type === 33), a = recs.find(r => r.type === 1), ptr = recs.find(r => r.type === 12);
          if (!ptr && !srv) return;
          const ip = a ? a.data : rinfo.address, port = srv ? srv.port : 8089;
          found.set(`${ip}:${port}`, { address: `${ip}:${port}`, name: ptr ? ptr.data.split("._channels_dvr")[0] : (srv ? srv.target : ""), via: "Bonjour" });
        } catch { /* not ours */ }
      });
      sock.on("error", done);
      sock.bind(0, () => { sock.send(q, 5353, "224.0.0.251"); setTimeout(done, timeout); });
    } catch { resolve([]); }
  });
}
function gateway() { // the default route's gateway: on a bridge network, the machine the container runs on
  try {
    for (const line of fs.readFileSync("/proc/net/route", "utf8").split("\n").slice(1)) {
      const f = line.trim().split(/\s+/);
      if (f[1] === "00000000" && f[2] && f[2] !== "00000000") { const h = f[2]; return [6, 4, 2, 0].map(i => parseInt(h.slice(i, i + 2), 16)).join("."); }
    }
  } catch { /* not Linux */ }
  return null;
}
async function discover() {
  const cands = new Map(), add = (address, via, name = "") => { if (!cands.has(address)) cands.set(address, { address, via, name }); };
  for (const f of await mdnsQuery()) add(f.address, f.via, f.name);
  if (hostAlias) add(`${hostAlias}:8089`, "this server");
  const gw = gateway(); if (gw && container) add(`${gw}:8089`, "this server's network");
  add("localhost:8089", "this machine");
  const checked = await Promise.all([...cands.values()].map(async c => {
    try { const devs = await (await request(normaliseDvr(c.address) + "/devices", { timeout: 2.5, accept: "application/json" })).json(); return Array.isArray(devs) ? { ...c, sources: devs.length } : null; }
    catch { return null; }
  }));
  return checked.filter(Boolean);
}

// ---------------------------------------------------------------- logos
// A same-origin copy of a channel logo, so the page can tell dark logos from light ones. A logo this server can't
// reach by its own address (e.g. served by a program on the DVR's machine while this runs in a container) is tried
// on the DVR's machine, same port and path.
// Kept on disk (DATA_DIR/logos), so restarts and redeploys don't fetch them all again; each is checked for a newer
// version once a day ("has this changed?", so usually nothing is downloaded). A failure is remembered for 10 minutes.
const LOGO_DIR = path.join(DATA_DIR, "logos"), LOGO_RECHECK = 24 * 3600 * 1000, LOGO_FAIL = 10 * 60 * 1000;
const logoFailed = new Map();
// A logo server that doesn't answer is skipped for a while, so a page of its logos fails fast instead of each one
// waiting for its own timeout (and holding one of the browser's few connections to this app meanwhile)
const LOGO_HOST_DOWN = 5 * 60 * 1000, logoHostDown = new Map();
const hostOf = u => { try { return new URL(u).host; } catch { return ""; } };
// Bumped by "Refresh logos" so browsers (which keep each logo for a day) ask again instead of using their copy
const LOGO_GEN_FILE = path.join(DATA_DIR, "logo_gen.json");
let logoGen = (readJson(LOGO_GEN_FILE) || {}).gen || 0;
function onDvrHost(url) {
  try {
    const d = new URL(S.dvr), p = new URL(url);
    if (!d.hostname || p.hostname === d.hostname) return "";
    p.hostname = d.hostname; return p.href;
  } catch { return ""; }
}
const logoKey = url => require("node:crypto").createHash("sha1").update(url).digest("hex").slice(0, 24);
async function downloadLogo(url, meta = null) {
  let tries = [url, url];
  while (tries.length) {
    const u = tries.shift();
    if (Date.now() - (logoHostDown.get(hostOf(u)) || 0) < LOGO_HOST_DOWN) { if (u === url && onDvrHost(url)) { tries = [onDvrHost(url)]; continue; } break; }
    try {
      const headers = { "User-Agent": "Mozilla/5.0 (ChannelsLineup)" };
      if (meta && meta.etag) headers["If-None-Match"] = meta.etag;
      if (meta && meta.modified) headers["If-Modified-Since"] = meta.modified;
      const r = await fetch(u, { headers, signal: AbortSignal.timeout(8000) });
      if (r.status === 304 && meta) return { ...meta, checked: Date.now(), unchanged: true };
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const type = (r.headers.get("content-type") || "image/png").split(";")[0].trim().toLowerCase();
      if (!/^image\//.test(type) && type !== "application/octet-stream") throw new Error(`not an image (${type})`);
      const body = await readCapped(r, 4 * 1024 * 1024);
      return { type: type === "application/octet-stream" ? "image/png" : type, etag: r.headers.get("etag") || "", modified: r.headers.get("last-modified") || "", checked: Date.now(), body };
    } catch (e) {
      if (u !== url) break;
      const msg = `${new URL(url).host}: ${why(e)}`;
      if (S.imgError !== msg) log(`Logo couldn't be fetched (${msg})`);
      S.imgError = msg; S.imgErrorPublic = `a logo server${onDvrHost(url) ? " (on the DVR's machine)" : ""}: ${why(e)}`; // diagnostics leave out addresses
      const unreachable = ["ECONNREFUSED", "ENETUNREACH", "EHOSTUNREACH", "ENOTFOUND", "EAI_AGAIN"].includes(errCode(e)) || e?.name === "TimeoutError";
      if (unreachable) logoHostDown.set(hostOf(u), Date.now()); // the host itself isn't answering: don't retry it, or its other logos
      if (unreachable && onDvrHost(url)) tries = [onDvrHost(url)];
      else if (unreachable) break;
      else await new Promise(r => setTimeout(r, 200));
    }
  }
  return null;
}
// Several rows with the same logo ask at once: one download serves them all
const logoPending = new Map();
function fetchImg(url) {
  if (!logoPending.has(url)) logoPending.set(url, fetchImgNow(url).finally(() => logoPending.delete(url)));
  return logoPending.get(url);
}
async function fetchImgNow(url) {
  const k = logoKey(url), file = path.join(LOGO_DIR, k), metaFile = file + ".json";
  const meta = readJson(metaFile);
  if (meta && fs.existsSync(file)) {
    if (Date.now() - (meta.checked || 0) > LOGO_RECHECK) { // serve what we have; refresh in the background
      meta.checked = Date.now(); writeJson(metaFile, meta);
      downloadLogo(url, meta).then(n => { if (n && !n.unchanged) { fs.writeFileSync(file, n.body); const { body, ...m } = n; writeJson(metaFile, { ...m, url }); } }).catch(() => {});
    }
    return [fs.readFileSync(file), meta.type];
  }
  if (Date.now() - (logoFailed.get(url) || 0) < LOGO_FAIL) return null;
  const n = await downloadLogo(url);
  if (!n) { logoFailed.set(url, Date.now()); return null; }
  logoFailed.delete(url);
  try { fs.mkdirSync(LOGO_DIR, { recursive: true }); fs.writeFileSync(file, n.body); const { body, ...m } = n; writeJson(metaFile, { ...m, url }); } catch { /* serve it anyway */ }
  return [n.body, n.type];
}

// Guide profiles for the page: one read at a time (a request while one is under way gets that one)
let guideInflight = null;
function guideFor(refresh) {
  if (guideInflight && (!refresh || guideInflight.refresh)) return guideInflight.p;
  const p = E.guideProfiles(io, E.GUIDE_HOURS, refresh).finally(() => { if (guideInflight && guideInflight.p === p) guideInflight = null; });
  guideInflight = { refresh, p };
  return p;
}

// ---------------------------------------------------------------- HTTP
const PAGE_FILE = path.join(HERE, "src", "ui.html"), ENGINE_FILE = path.join(HERE, "src", "engine.js"), GUIDE_FILE = path.join(HERE, "docs", "USER_GUIDE.md");
// What the page may reach on the DVR through this server, and how. The README promises that only channel
// collections can be changed, and that the app never deletes one: so collections take GET, POST (create) and
// PUT (save), and everything else is read only.
const PROXY_PREFIXES = ["/dvr/collections/channels"];
const READ_ONLY = ["/devices", "/settings", "/providers/m3u/sources"];
const under = (p, x) => p === x || p.startsWith(x + "/");
// Text bigger than a few KB (the page, the engine, channel lists, guide data) goes gzipped when the browser accepts it
const zlib = require("node:zlib");
const send = (res, code, body, type = "application/json") => {
  if (res.headersSent) return;
  const buf = Buffer.isBuffer(body) ? body : Buffer.from(typeof body === "string" ? body : JSON.stringify(body));
  const head = { "Content-Type": type, "Cache-Control": "no-store", Vary: "Accept-Encoding" };
  if (buf.length > 4096 && /json|text|javascript/.test(type) && /\bgzip\b/.test(res.req?.headers["accept-encoding"] || ""))
    return zlib.gzip(buf, { level: 5 }, (err, z) => {
      if (res.headersSent) return;
      if (err) { res.writeHead(code, { ...head, "Content-Length": buf.length }); return res.end(buf); }
      res.writeHead(code, { ...head, "Content-Encoding": "gzip", "Content-Length": z.length }); res.end(z);
    });
  res.writeHead(code, { ...head, "Content-Length": buf.length }); res.end(buf);
};
// A request's body, up to 50 MB (a layout or a collection is far smaller; anything bigger is a mistake or worse)
const BODY_MAX = 50 * 1024 * 1024;
const readBody = req => new Promise((ok, fail) => {
  const parts = []; let n = 0;
  req.on("data", c => { n += c.length; if (n > BODY_MAX) { fail(Object.assign(new Error("request too large"), { status: 413 })); req.destroy(); } else parts.push(c); });
  req.on("end", () => ok(Buffer.concat(parts))); req.on("error", fail);
});
// At most `max` bytes of a fetch response, without reading the rest
async function readCapped(r, max) {
  const len = Number(r.headers.get("content-length") || 0);
  if (len > max) throw new Error(`too large (${len} bytes)`);
  const out = []; let n = 0;
  for await (const chunk of r.body) { n += chunk.length; if (n > max) throw new Error("too large"); out.push(chunk); }
  return Buffer.concat(out.map(c => Buffer.from(c)));
}
const jsonBody = async req => { const b = (await readBody(req)).toString("utf8"); return b ? JSON.parse(b) : {}; };
// A change requested by some other website's page (a browser on your network can be told to send one): browsers
// say which page a request comes from, so only the app's own page may change things. No Origin (curl, scripts): allowed.
function foreignOrigin(req) {
  if (req.method === "GET" || req.method === "HEAD") return false;
  const o = req.headers.origin;
  if (!o) return false;
  try { return new URL(o).host.toLowerCase() !== String(req.headers.host || "").toLowerCase(); } catch { return true; }
}
async function proxy(req, res, p) {
  const body = ["GET", "HEAD"].includes(req.method) ? null : await readBody(req);
  const m = /^\/dvr\/collections\/channels\/([^/?]+)$/.exec(p);
  if (req.method === "PUT" && m && body) { try { await beforePut(decodeURIComponent(m[1]), JSON.parse(body.toString("utf8"))); } catch { /* not JSON: forwarded as is */ } }
  try {
    const u = new URL(req.url, "http://x");
    const r = await fetch(S.dvr + u.pathname + u.search, { method: req.method, body, headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}) }, signal: AbortSignal.timeout(120000) });
    if (/\/welcome\/?$/.test(new URL(r.url).pathname)) throw new DvrNotSetUp(`The Channels DVR at ${new URL(S.dvr).origin} isn't set up yet: open it in a browser and sign in to your Channels account first`);
    send(res, r.status, Buffer.from(await r.arrayBuffer()), r.headers.get("content-type") || "application/json");
  } catch (e) { throw e; }
}

async function route(req, res) {
  const u = new URL(req.url, "http://x"), p = u.pathname, method = req.method;
  if (foreignOrigin(req)) return send(res, 403, { error: "Changes are only accepted from Channels Lineup's own page." });
  if (method === "GET" && (p === "/" || p === "/index.html")) return send(res, 200, await fsp.readFile(PAGE_FILE), "text/html; charset=utf-8");
  if (method === "GET" && p === "/engine.js") return send(res, 200, await fsp.readFile(ENGINE_FILE), "text/javascript; charset=utf-8");
  if (p === "/local/config" && method === "GET")
    return send(res, 200, { dvr: S.dvr, imgError: S.imgError, version: APP_VERSION, build: buildInfo(), dvrFrom: readState().dvr ? "app" : S.dvrDefaultFrom,
      dvrDefault: S.dvrDefault, dvrDefaultFrom: S.dvrDefaultFrom, runtime: `Node ${process.versions.node}`, container, hostAlias, logoGen, dataDir: DATA_DIR, setup: !env("NO_SETUP") });
  if (p === "/local/discover" && method === "GET") return send(res, 200, { found: await discover() });
  if (p === "/local/dvr" && (method === "POST" || method === "PUT")) { // Settings → Channels DVR: {dvr} (null = back to the default)
    const want = String((await jsonBody(req)).dvr || "").trim() || null;
    if (!want && !S.dvrDefault) return send(res, 400, { error: "Enter your Channels DVR's address, e.g. 192.168.1.50:8089." });
    const addr = want ? normaliseDvr(want) : S.dvrDefault;
    let n;
    try { n = (await (await request(addr + "/devices", { timeout: 6, accept: "application/json" })).json()).length; }
    catch (e) {
      if (e instanceof DvrNotSetUp) return send(res, 502, { error: e.message });
      const detail = e.status ? "" : await reachDetail(addr), msg = `No Channels DVR answered at ${bareAddr(addr)}. ` + (detail || why(e));
      warn(msg); return send(res, 502, { error: msg });
    }
    if (method === "PUT") { // connect: remember it and switch everything over
      await locked(() => {
        const st = readState();
        if (want) st.dvr = want; else delete st.dvr;
        writeState(st);
      });
      S.dvr = addr; diagSnap = { at: 0, snap: null }; E.guideCache.clear(); subscribeEvents();
      log(`Connected to Channels DVR at ${addr} (${n} source${n === 1 ? "" : "s"}), set in the app.`);
    }
    return send(res, 200, { ok: true, dvr: addr, sources: n });
  }
  if (p === "/local/reset" && method === "POST") { // Settings → Start over: forget everything this app stored
    const keepBackups = !!(await jsonBody(req)).keepBackups;
    await locked(async () => {
      resetGen++;
      for (const f of [LAYOUT_FILE, STATE_FILE]) await fsp.rm(f, { force: true });
      await fsp.rm(LOGO_DIR, { recursive: true, force: true }); logoFailed.clear(); logoHostDown.clear();
      if (!keepBackups) await fsp.rm(BACKUP_DIR, { recursive: true, force: true });
    });
    S.dvr = S.dvrDefault; diagSnap = { at: 0, snap: null }; E.guideCache.clear(); S.started = Date.now() / 1000; subscribeEvents();
    log(`Started over: layout, settings and update history cleared${keepBackups ? " (collection backups kept)" : " (and collection backups)"}.`);
    pageEvent({ type: "reset" });
    return send(res, 200, { ok: true });
  }
  if (p === "/local/help" && method === "GET") return send(res, 200, await fsp.readFile(GUIDE_FILE), "text/markdown; charset=utf-8");
  if (p === "/local/events" && method === "GET") { // updates and DVR changes, for open pages
    res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store", Connection: "keep-alive" });
    res.write(": hello\n\n"); pageStreams.add(res); req.on("close", () => pageStreams.delete(res)); res.on("error", () => pageStreams.delete(res)); return;
  }
  if (p === "/local/diagnostics" && method === "GET") return send(res, 200, await diagnostics(), "text/plain; charset=utf-8");
  if (p === "/local/layout") {
    if (method === "GET") { try { return send(res, 200, await fsp.readFile(LAYOUT_FILE)); } catch { return send(res, 200, "null"); } }
    if (method === "PUT") {
      const lay = await jsonBody(req);
      if (!lay || typeof lay !== "object" || Array.isArray(lay)) return send(res, 400, { error: "layout must be an object" });
      return locked(async () => {
        const cur = (readLayout() || {}).rev || 0;
        if ("rev" in lay && (lay.rev || 0) !== cur) return send(res, 409, { error: "layout changed by the scheduled update", rev: cur });
        return send(res, 200, { ok: true, rev: writeLayout(lay) });
      });
    }
  }
  if (p === "/local/update") {
    if (method === "GET") return send(res, 200, scheduleStatus());
    if (method === "POST") { // Update Now
      if (!S.dvr) return send(res, 409, { error: "No Channels DVR set yet. Enter its address to get started.", needsDvr: true });
      const rec = await runUpdate("manual");
      return rec ? send(res, 200, rec) : send(res, 409, { error: "An update is already running" });
    }
    if (method === "PUT") { // {every: minutes, 0 = off, null = back to the default}
      const body = await jsonBody(req);
      await locked(() => {
        const st = readState();
        if (body.every === null || body.every === undefined) delete st.every; else st.every = Math.max(0, Math.trunc(Number(body.every)) || 0);
        writeState(st);
      });
      return send(res, 200, scheduleStatus());
    }
  }
  if (p === "/local/logos/refresh" && method === "POST") { // fetch every logo again: drop the disk cache and failures
    let n = 0; try { n = (await fsp.readdir(LOGO_DIR)).filter(f => !f.endsWith(".json")).length; } catch { /* none yet */ }
    await fsp.rm(LOGO_DIR, { recursive: true, force: true }); logoFailed.clear(); logoHostDown.clear(); S.imgError = "";
    logoGen = Date.now(); writeJson(LOGO_GEN_FILE, { gen: logoGen });
    log(`Logos: cleared ${n} cached logo${n === 1 ? "" : "s"}; each is fetched again when next shown`);
    return send(res, 200, { cleared: n, logoGen });
  }
  if (p === "/local/img" && method === "GET") {
    const url = u.searchParams.get("u") || "";
    try { if (!/^https?:$/.test(new URL(url).protocol)) throw 0; } catch { return send(res, 400, "{}"); }
    const hit = await fetchImg(url);
    if (!hit) return send(res, 404, "{}");
    // served from this app's own address, so make sure it can only ever be a picture: no sniffing, no scripts
    res.writeHead(200, { "Content-Type": hit[1], "Content-Length": hit[0].length, "Cache-Control": "max-age=86400",
      "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox" });
    return res.end(hit[0]);
  }
  if (p === "/local/fetch" && method === "GET") { // a playlist the page's engine needs (pages can't fetch other sites themselves)
    const url = u.searchParams.get("url") || "";
    try { if (!/^https?:$/.test(new URL(url).protocol)) throw 0; } catch { return send(res, 400, { error: "url must start with http:// or https://" }); }
    try { return send(res, 200, await (await request(url, { timeout: 60 })).text(), "text/plain; charset=utf-8"); }
    catch (e) { return send(res, 502, { error: `Couldn't fetch ${url}: ${why(e)}` }); }
  }
  const NEEDS_DVR = ["/local/m3u", "/local/stations", "/local/guide"];
  if (!S.dvr && (p.startsWith("/local/engine/") || NEEDS_DVR.includes(p) || PROXY_PREFIXES.some(x => under(p, x)) || READ_ONLY.some(x => under(p, x))))
    return send(res, 409, { error: "No Channels DVR set yet. Enter its address to get started.", needsDvr: true });
  if (p === "/local/m3u" && method === "GET") { // M3U sources' playlists (many=1: several at once, by source)
    if (!u.searchParams.has("many")) return send(res, 200, await E.m3uForDevice(io, u.searchParams.get("dev") || ""));
    const devs = u.searchParams.getAll("dev");
    const all = await Promise.all(devs.map(d => E.m3uForDevice(io, d).catch(e => ({ entries: [], origin: null, notes: [why(e)] }))));
    return send(res, 200, Object.fromEntries(devs.map((d, i) => [d, all[i]])));
  }
  if (p === "/local/stations" && method === "GET") { // stations' network affiliations, compact (the DVR's list is large)
    const g = u.searchParams.get("guide"); // the page will want guide data next: start reading it now
    if (g) guideFor(g === "refresh").catch(() => {});
    if (!S.stations || Date.now() - S.stations.at > 6 * 3600 * 1000 || S.stations.dvr !== S.dvr)
      S.stations = { at: Date.now(), dvr: S.dvr, t: E.stationTable(await io.json("/dvr/guide/stations", { timeout: 60 }).catch(() => ({}))) };
    return send(res, 200, S.stations.t);
  }
  if (p === "/local/guide" && method === "GET") return send(res, 200, await guideFor(u.searchParams.has("refresh"))); // guide profiles (an hour)
  if (p === "/local/engine/versions" && method === "POST") { // {slug}: earlier versions of a collection the app overwrote
    const slug = String((await jsonBody(req)).slug || "");
    return send(res, 200, { versions: readBackups(slug).map(v => ({ at: v.at, items: v.items })) });
  }
  if (p === "/local/engine/restore" && method === "POST") { // {slug, at}: put an earlier version back (backing up the current one)
    const body = await jsonBody(req), slug = String(body.slug || ""), v = readBackups(slug).find(v => v.at === body.at);
    if (!v) return send(res, 404, { error: "no such version" });
    const fresh = (await io.json(`/dvr/collections/channels/${E.quote(slug)}`)) || {};
    await io.send("PUT", `/dvr/collections/channels/${E.quote(slug)}`, { ...fresh, items: v.items }); // backs up the current contents first
    // lastSaved is left alone: the app now sees the collection as changed in Channels, so a save asks before
    // overwriting it and scheduled updates leave it as restored
    return send(res, 200, { ok: true, items: v.items.length });
  }
  if (READ_ONLY.some(x => under(p, x))) return method === "GET" ? proxy(req, res, p) : send(res, 405, { error: "read only" });
  if (PROXY_PREFIXES.some(x => under(p, x))) return ["GET", "POST", "PUT"].includes(method) ? proxy(req, res, p) : send(res, 405, { error: "collections can be read, created and saved, not deleted" });
  send(res, 404, { error: "not found" });
}

const server = http.createServer(async (req, res) => {
  const t0 = Date.now();
  try { await route(req, res); }
  catch (e) {
    if (e instanceof DvrNotSetUp) return send(res, 502, { error: e.message });
    if (e instanceof SyntaxError) return send(res, 400, { error: "That request wasn't valid JSON." });
    if (e.status === 413) return send(res, 413, { error: "That request is too large." });
    if (e.status) return send(res, 502, { error: `The Channels DVR answered ${req.url.split("?")[0]} with HTTP ${e.status}.` });
    if (errCode(e) || e.name === "TimeoutError" || /fetch failed/.test(e.message)) {
      const detail = S.dvr ? await reachDetail(S.dvr) : "";
      warn(`Couldn't reach the Channels DVR at ${bareAddr(S.dvr)} (${req.method} ${req.url.split("?")[0]}): ${why(e)}. ${detail}`);
      return send(res, 502, { error: `Couldn't reach the Channels DVR at ${bareAddr(S.dvr)}. ` + (detail || why(e)) });
    }
    warn(e.stack || String(e));
    send(res, 500, { error: `Something went wrong: ${e.message}` });
  } finally {
    if (env("VERBOSE")) log(`${req.method} ${req.url} ${res.statusCode} ${Date.now() - t0} ms`);
  }
});

server.listen(opt.port, opt.host, async () => {
  const [ev, src] = every();
  if (!S.dvr) log("No Channels DVR set yet: open the page and enter its address.");
  else {
    try {
      const n = (await (await request(S.dvr + "/devices", { timeout: 5, accept: "application/json" })).json()).length;
      log(`Connected to Channels DVR at ${S.dvr} (${n} source${n === 1 ? "" : "s"})${readState().dvr ? " (address set in the app)" : S.dvrDefaultFrom ? ` (from ${S.dvrDefaultFrom})` : ""}.`);
    } catch (e) { warn(`Warning: couldn't reach Channels DVR at ${S.dvr} (${why(e)}). The page will still start; check the address in the app's Settings.`); }
  }
  subscribeEvents();
  log(`Scheduled update: ${ev ? `every ${ev} min` : "off"} (${{ app: "set in the app", env: "UPDATE_EVERY", default: "default" }[src]})`);
  const url = `http://localhost:${opt.port}/`;
  log(`Channels Lineup ${APP_VERSION} running at ${url} (listening on ${opt.host}; data in ${DATA_DIR}) (Ctrl+C to stop)`);
  if (!opt.noBrowser) {
    const [cmd, a] = process.platform === "darwin" ? ["open", [url]] : process.platform === "win32" ? ["cmd", ["/c", "start", "", url]] : ["xdg-open", [url]];
    try { spawn(cmd, a, { stdio: "ignore", detached: true }).on("error", () => {}).unref(); } catch { /* no browser */ }
  }
});
server.on("error", e => { warn(e.code === "EADDRINUSE" ? `Port ${opt.port} is already in use: is Channels Lineup already running? (Use --port to pick another.)` : e.message); process.exit(1); });
process.on("SIGTERM", () => process.exit(0));
process.on("SIGINT", () => { console.log("\nStopped."); process.exit(0); });
