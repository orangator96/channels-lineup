// Talking to the Channels DVR from Node: the engine's `io` (see src/engine.js), plus the error details the
// app shows when the DVR can't be reached. Node 20+ (global fetch), no packages.
"use strict";
const dns = require("node:dns").promises, net = require("node:net");

class DvrNotSetUp extends Error {}
const bareAddr = u => String(u || "").replace(/^https?:\/\//, "");
function normaliseDvr(addr) {
  addr = String(addr).trim().replace(/\/+$/, "");
  if (!/^https?:\/\//.test(addr)) addr = "http://" + addr;
  const host = addr.split("://")[1].split("/")[0];
  if (!/:\d+$/.test(host) || /^\[[^\]]*\]$/.test(host)) addr += ":8089";
  return addr;
}
// An error's cause in plain words ("connection refused", "timed out", ...)
function why(e) {
  const c = (e && e.cause) || e || {};
  if (e && e.name === "TimeoutError" || c.name === "TimeoutError") return "timed out";
  const code = c.code || (c.errors && c.errors[0] && c.errors[0].code);
  return ({ ECONNREFUSED: "connection refused", ENETUNREACH: "network is unreachable", EHOSTUNREACH: "no route to host",
    ENOTFOUND: "name not found", EAI_AGAIN: "name lookup failed", ECONNRESET: "connection reset", ETIMEDOUT: "timed out" })[code]
    || (c.message || (e && e.message) || "error");
}
const errCode = e => { const c = (e && e.cause) || e || {}; return c.code || (c.errors && c.errors[0] && c.errors[0].code) || null; };

async function request(url, { method = "GET", body = null, timeout = 30, accept = "*/*" } = {}) {
  const r = await fetch(url, { method, body, redirect: "follow", signal: AbortSignal.timeout(timeout * 1000),
    headers: { "User-Agent": "ChannelsLineup/2", Accept: accept, ...(body !== null ? { "Content-Type": "application/json" } : {}) } });
  // a Channels DVR that hasn't been signed in to yet sends every API call to its welcome page
  if (/\/welcome\/?$/.test(new URL(r.url).pathname) && !url.includes("/welcome"))
    throw new DvrNotSetUp(`The Channels DVR at ${new URL(url).origin} isn't set up yet: open it in a browser and sign in to your Channels account first`);
  if (!r.ok) { const e = new Error(`HTTP ${r.status} from ${new URL(url).pathname}`); e.status = r.status; e.body = await r.text().catch(() => ""); throw e; }
  return r;
}

// The engine's io for a DVR. opts.beforePut(slug, newBody): called before a collection is overwritten (backups).
function dvrIo(base, opts = {}) {
  const abs = p => /^https?:\/\//.test(p) ? p : base() + p;
  return {
    get cacheKey() { return base(); },
    async json(path, { timeout = 30 } = {}) { const t = await (await request(abs(path), { timeout, accept: "application/json" })).text(); return t ? JSON.parse(t) : null; },
    async text(path, { timeout = 30 } = {}) { return (await request(abs(path), { timeout })).text(); },
    async send(method, path, body) {
      const m = /^\/dvr\/collections\/channels\/([^/]+)$/.exec(path);
      if (method === "PUT" && m && opts.beforePut) await opts.beforePut(decodeURIComponent(m[1]), body);
      const t = await (await request(abs(path), { method, body: JSON.stringify(body), accept: "application/json" })).text();
      try { return t ? JSON.parse(t) : null; } catch { return null; }
    },
    log: opts.log || (() => {}),
  };
}

// Why the DVR can't be reached, seen from this server: what its name resolves to here (in a container that can
// differ from your computer) and what happened with each address. "" if that can't be worked out.
async function reachDetail(url) {
  try {
    const u = new URL(url), host = u.hostname.replace(/^\[|\]$/g, ""), port = +u.port || (u.protocol === "https:" ? 443 : 80);
    let addrs;
    if (net.isIP(host)) addrs = [{ address: host, family: net.isIP(host) }];
    else try { addrs = await dns.lookup(host, { all: true }); }
    catch (e) { return `This server can't look up the name ${host} (${why(e)}). Try the DVR's IP address instead.`; }
    const seen = [], res = [];
    for (const a of addrs) {
      if (seen.includes(a.address)) continue;
      seen.push(a.address);
      res.push(await new Promise(done => {
        const s = net.connect({ host: a.address, port, family: a.family, timeout: 3000 });
        s.on("connect", () => { s.destroy(); done(`${a.address} accepts connections`); });
        s.on("timeout", () => { s.destroy(); done(`${a.address} doesn't answer`); });
        s.on("error", e => done(`${a.address}: ${why(e)}`));
      }));
    }
    let out = seen.includes(host) ? "From this server, " + res.join("; ") : `From this server, ${host} is ` + res.join("; ");
    if (seen.some(a => a.includes(":")) && res.some(r => r.split(": ")[0].includes(":") && /unreachable|not supported/.test(r))) out += ". IPv6 doesn't work here, so use the DVR's IPv4 address";
    return out + ".";
  } catch { return ""; }
}

module.exports = { DvrNotSetUp, bareAddr, normaliseDvr, why, errCode, request, dvrIo, reachDetail };
