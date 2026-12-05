// Channels Lineup engine: everything that decides where channels go, used by both the page (in the browser)
// and the server (scheduled updates). It never talks to the DVR directly: it's handed an `io` object:
//   io.json(path, {timeout})       GET a DVR path ("/devices"), parsed JSON
//   io.text(urlOrPath, {timeout})  GET text: a DVR path, or an absolute URL (playlists, guide data)
//   io.send(method, path, body)    PUT/POST JSON to a DVR path, parsed JSON reply (or null)
//   io.log(msg)                    one line for the log (optional)
//   io.progress(msg)               what's being read right now, while channels load (optional)
//   io.m3u(deviceId), io.guide(refresh)   optional: the playlist / guide data already read elsewhere (the page asks
//                                  the server, which reads them once and keeps the guide for an hour)
// The page's io goes through the server (which forwards to the DVR); the server's io talks to the DVR itself.
// See DESIGN.md → Engine.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.Engine = factory();
})(typeof self !== "undefined" ? self : this, function () {
"use strict";

// ---------------------------------------------------------------- Python-compatible helpers
// Layouts written by earlier versions are read as-is, and stored hashes must match, so a few things are done
// exactly as before: String(), number parsing, natural sort keys, rounding and JSON for hashes.
const jstr = v => v === null || v === undefined ? "" : typeof v === "boolean" ? (v ? "true" : "false") : String(v);
const truthy = v => !(v === null || v === undefined || v === false || v === 0 || v === "" || Number.isNaN(v)
  || (Array.isArray(v) && !v.length) || (typeof v === "object" && !Array.isArray(v) && Object.keys(v).length === 0));
const first = (...vals) => { for (const v of vals) if (truthy(v)) return v; return vals.length ? vals[vals.length - 1] : null; };
const NUM_RE = /^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)/;
const numVal = n => { const m = NUM_RE.exec(jstr(n)); return m ? parseFloat(m[1]) : 1e9; };
const nat = s => String(s || "").toLowerCase().split(/(\d+)/).map((p, i) => i % 2 ? parseInt(p, 10) : p);
// round() as Python does it: halves go to the even neighbour
const pyRound = x => { const f = Math.floor(x), d = x - f; return d > 0.5 ? f + 1 : d < 0.5 ? f : (f % 2 === 0 ? f : f + 1); };
function cmp(a, b) {
  if (Array.isArray(a)) {
    for (let i = 0; i < Math.min(a.length, b.length); i++) { const c = cmp(a[i], b[i]); if (c) return c; }
    return a.length - b.length;
  }
  if (typeof a === "number" && typeof b === "number") return a < b ? -1 : a > b ? 1 : 0;
  a = String(a); b = String(b); return a < b ? -1 : a > b ? 1 : 0;
}
// list.sort(key=..., reverse=...) in place, stable both ways
function sortBy(arr, key, reverse = false) {
  const dec = arr.map((x, i) => [key(x), i, x]);
  dec.sort((p, q) => (reverse ? -cmp(p[0], q[0]) : cmp(p[0], q[0])) || p[1] - q[1]);
  for (let i = 0; i < dec.length; i++) arr[i] = dec[i][2];
  return arr;
}
// json.dumps(x) with Python's default separators and ASCII escaping (for the default-rule hashes)
function pyDumps(x) {
  if (Array.isArray(x)) return "[" + x.map(pyDumps).join(", ") + "]";
  if (x && typeof x === "object") return "{" + Object.keys(x).map(k => pyDumps(k) + ": " + pyDumps(x[k])).join(", ") + "}";
  if (typeof x === "string") return JSON.stringify(x).replace(/[\u007f-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
  if (x === true) return "true"; if (x === false) return "false"; if (x === null || x === undefined) return "null";
  return JSON.stringify(x);
}
function sha1(str) {
  const b = new TextEncoder().encode(str), n = b.length, w = [], H = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0];
  for (let i = 0; i < n; i++) w[i >> 2] |= b[i] << (24 - (i % 4) * 8);
  w[n >> 2] |= 0x80 << (24 - (n % 4) * 8);
  const len = ((n + 8) >> 6) * 16 + 16; for (let i = 0; i < len; i++) w[i] |= 0;
  w[len - 1] = n * 8;
  const rol = (x, k) => (x << k) | (x >>> (32 - k));
  for (let i = 0; i < len; i += 16) {
    const W = w.slice(i, i + 16); let [a, bb, c, d, e] = H;
    for (let t = 0; t < 80; t++) {
      if (t >= 16) W[t] = rol(W[t - 3] ^ W[t - 8] ^ W[t - 14] ^ W[t - 16], 1);
      const f = t < 20 ? (bb & c) | (~bb & d) : t < 40 ? bb ^ c ^ d : t < 60 ? (bb & c) | (bb & d) | (c & d) : bb ^ c ^ d;
      const k = t < 20 ? 0x5A827999 : t < 40 ? 0x6ED9EBA1 : t < 60 ? 0x8F1BBCDC : 0xCA62C1D6;
      const tmp = (rol(a, 5) + f + e + k + W[t]) | 0; e = d; d = c; c = rol(bb, 30); bb = a; a = tmp;
    }
    H[0] = (H[0] + a) | 0; H[1] = (H[1] + bb) | 0; H[2] = (H[2] + c) | 0; H[3] = (H[3] + d) | 0; H[4] = (H[4] + e) | 0;
  }
  return H.map(h => (h >>> 0).toString(16).padStart(8, "0")).join("");
}
let idGen = () => "g" + Array.from({ length: 7 }, () => "0123456789abcdefghijklmnopqrstuvwxyz"[Math.floor(Math.random() * 36)]).join("");
const newId = () => idGen();
const setIdGen = f => { idGen = f; }; // tests: predictable ids
const clone = x => JSON.parse(JSON.stringify(x));
const quote = s => encodeURIComponent(s).replace(/[!'()*]/g, c => "%" + c.charCodeAt(0).toString(16).toUpperCase());

// ---------------------------------------------------------------- Filing tables (the defaults' source)
const UNSORTED = "__unsorted", EXCLUDED = "__excluded";
const TYPE_DEFAULT_NAMES = { Locals: "Local Stations" };
// Channel-name rules, in priority order: first match wins (Entertainment last: it names networks).
const TYPE_RULES = [
  ["News", String.raw`\b(news|cnn|hln|msnbc|cnbc|fox business|bloomberg|bbc|c-?span|newsmax|newsnation|weather|accuweather|abc news|cbs news|nbc news|sky news|al jazeera|euronews|france 24|dw|i24|cheddar|reuters|scripps news|livenow|court tv|nhk)(?![a-z])`],
  ["Sports", String.raw`\b(espn|sec network|acc ?n|big ten|btn|fs1|fs2|fox sports|nfl|nba|mlb|nhl|golf|tennis|bein|cbs sports|nbc sports|sportsnet|stadium|wwe|ufc|olympic|racing|motor ?trend|speed|sportsman|fubo sports|pac-?12|longhorn|marquee|yes network|nesn|msg|bally|sny|root sports|redzone|willow|dazn|pga|fight|boxing|horse|tvg|fanduel)(?![a-z])`],
  ["Movies", String.raw`\b(hbo|cinemax|max|showtime|starz|encore|tcm|turner classic|fxm|fx movie|movie|movies|cinema|mgm|epix|flix|hallmark movies|lifetime movie|lmn|retroplex|indieplex|sony movie|great american|film|grit)(?![a-z])`],
  ["Kids & Family", String.raw`\b(disney|nick|nickelodeon|nicktoons|teennick|cartoon|boomerang|pbs kids|universal kids|babyfirst|baby|kids|discovery family|toons|sprout|ryan|pocket\.?watch|lego|sesame|pok[eé]mon|duck ?tv)(?![a-z])`],
  ["Music", String.raw`\b(music|stingray|bet jams|revolt|axs|vevo|qello|qwest|radio|hits|country|jazz|classical|karaoke)(?![a-z])`],
  ["Documentary & Learning", String.raw`\b(discovery|history|nat ?geo|national geographic|science|smithsonian|animal planet|military|ahc|american heroes|curiosity|magellan|pbs|create|world channel|nasa|love nature|wild|documentar)`],
  ["Lifestyle", String.raw`\b(hgtv|food|cooking|travel|tlc|diy|magnolia|up tv|fyi|tastemade|bon app[eé]tit|home|garden|fashion|style|real ?estate|qvc|hsn|shop)(?![a-z])`],
  ["Spanish", String.raw`\b(univision|telemundo|unimas|galavision|estrella|azteca|cnn en espa[ñn]ol|espn deportes|tudn|fox deportes|discovery en espa[ñn]ol|universo|canal|cine|novelas|latino|espa[ñn]ol|en vivo|pura|vix)(?![a-z])`],
  ["Religious", String.raw`\b(ewtn|tbn|daystar|church|gospel|god|faith|catholic|christian|bible|byu|inspiration|jewish|hillsong)(?![a-z])`],
  ["Classic TV", String.raw`\b(me ?tv|metv|antenna|cozi|decades|buzzr|catchy|retro|classic|tv land|heroes & icons|h&i|story television|rewind|start tv|movies!|charge|comet|laff|bounce|court tv mystery|ion mystery|dabl|gettv|circle)(?![a-z])`],
  ["Entertainment", String.raw`\b(usa|tnt|tbs|fx|fxx|syfy|a&e|paramount|comedy|e!|freeform|bet|vice|trutv|cw|abc|cbs|nbc|fox|mynetwork|pop|ovation|bravo|logo|reelz|game show|gsn|adult swim|tv one|cleo|mtv|vh1|cmt|lifetime|oxygen|we tv|wetv|own|investigation discovery|amc|ifc|sundance)(?![a-z])`],
];
// Generic words that show up in M3U group-title / tvc-guide-genres values
const GENRE_RULES = [
  ["Locals", String.raw`^(local|locals|antenna|ota|over the air|local channels|local stations)$`],
  ["News", String.raw`news|weather|politic|business|finance`],
  ["Sports", String.raw`sport|football|soccer|basketball|baseball|hockey|racing|fight|ppv|league`],
  ["Kids & Family", String.raw`kid|child|family|cartoon|anim|junior|teen`],
  ["Movies", String.raw`movie|film|cinema|premium`],
  ["Music", String.raw`music|radio|concert`],
  ["Documentary & Learning", String.raw`docu|science|nature|history|learn|educat|knowledge|discover`],
  ["Lifestyle", String.raw`lifestyle|food|cook|home|travel|reality|shopping|fashion|outdoor`],
  ["Spanish", String.raw`spanish|latino|latin|espa[ñn]ol|en espa|hispan`],
  ["Religious", String.raw`relig|faith|christian|gospel|church|spiritual`],
  ["Classic TV", String.raw`classic|retro|vintage|oldies|westerns?`],
  ["Entertainment", String.raw`entertain|comedy|drama|series|general|variety|crime|mystery|game show|tv shows?`],
];
// Gracenote guide categories/genres -> type
const GUIDE_RULES = [
  ["Movies", String.raw`^(movie|feature film|tv movie|short film)$`],
  ["Sports", String.raw`sport`],
  ["News", String.raw`news|weather|public affairs|politic|business|consumer|law`],
  ["Kids & Family", String.raw`child|animated|anime|cartoon|kids|family`],
  ["Music", String.raw`music|concert`],
  ["Documentary & Learning", String.raw`documentary|science|nature|history|educational|biography|technology|animals|environment|military`],
  ["Lifestyle", String.raw`cooking|food|home|garden|travel|reality|shopping|fashion|auto|outdoor|fishing|hunting|house|how-to|health|fitness|exercise|parenting|self improvement`],
  ["Religious", String.raw`religio|spiritual`],
  ["Entertainment", String.raw`comedy|drama|sitcom|crime|mystery|suspense|action|adventure|game show|talk|soap|variety|horror|science fiction|fantasy|romance|western|thriller|awards|entertainment|standup`],
];
// Guide categories that say how a programme is packaged, not what it's about ("Sports event" is kept: it's content)
const GUIDE_SKIP = /^(series|special|episode|paid programming|miniseries|theatre event)$/i;
// broadcast networks; digits may follow ("FOX28", "CBS12"), letters may not ("Foxtel", "Ionic")
const NETWORK_RE = String.raw`\b(abc|cbs|nbc|fox|pbs|cw|my ?network ?tv|mntv|mytv|ion|telemundo|univision|unimas)(?![a-z])`;
const PALETTE = ["#4f8cff", "#3ecf8e", "#f5a524", "#ef5b5b", "#b67cff", "#2fc6d6", "#ff7ab6", "#a3d35a", "#ff9156", "#8f9bb3", "#5ad1a3", "#e3c65b"];
const DEFAULT_GROUPS = ["Locals", "News", "Sports", "Entertainment", "Movies", "Kids & Family", "Documentary & Learning",
  "Lifestyle", "Classic TV", "Music", "Spanish", "Religious"];

const isHdhr = dev => {
  const did = String(dev.DeviceID || ""), prov = String(dev.Provider || "").toLowerCase();
  if (/^[a-z]+-/i.test(did)) return false;
  if (prov && !/hdhr|hdhomerun|silicondust/.test(prov)) return false;
  return /^[0-9a-f]{8}$/i.test(did) || /hdhr|hdhomerun|silicondust/.test(prov);
};
const isM3u = dev => /^m3u-/i.test(dev.DeviceID || "") || /m3u/i.test(dev.Provider || "");
const normName = n => String(n || "").toLowerCase().replace(/\((east|west|pacific|hd)\)|\b(hd|hdtv|east|west)\b/g, "").replace(/[^a-z0-9]+/g, "");
const firstGroup = g => String(g || "").split(";")[0].trim();
const collName = c => (c && (c.name || c.title || c.slug)) || null;

// ---------------------------------------------------------------- Rules
// Where a channel goes is decided by layout.rules: one list of rules, each belonging to a group. The built-in
// categories are just the default rules (seeded from the tables above), stored and edited like any other.
const RULE_KINDS = ["custom", "networks", "channel", "names", "playlist", "guide", "language", "categories"];
// How long a stretch of guide data is profiled: long enough that one evening of films doesn't make a network a
// movie channel
const GUIDE_HOURS = 72;
// A channel's whole name, compared with the known-network rules: lower case, no HD/East/West, punctuation as spaces
// ("TNT HD" → "tnt", "A&E" → "a e", "E!" → "e")
const chanName = n => String(n || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\((east|west|pacific|hd)\)/g, " ").replace(/[^a-z0-9]+/g, " ")
  .replace(/\b(hd|hdtv|east|west|pacific)\b/g, " ").replace(/\s+/g, " ").trim();
// Well-known networks by their whole name: what they are, whatever today's listings happen to hold (TNT and TBS
// air plenty of films and games, but they're general entertainment)
const KNOWN_CHANNELS = [
  ["Entertainment", ["tbs", "tnt", "usa", "usa network", "fx", "fxx", "amc", "bravo", "freeform", "paramount network", "syfy", "ifc",
    "sundance", "sundancetv", "sundance tv", "bbc america", "comedy central", "lifetime", "oxygen", "we tv", "wetv", "pop", "pop tv",
    "reelz", "a e", "ae", "aetv", "tru", "bbca", "bet", "vh1", "e", "e entertainment", "own", "trutv", "tru tv", "game show network", "gsn", "ion", "ion television",
    "investigation discovery", "id", "cmt", "mtv"]],
  ["Movies", ["tcm", "turner classic movies", "fxm", "fx movie channel", "hallmark channel", "hallmark movies mysteries",
    "hallmark movies and mysteries", "hallmark family", "lmn", "lifetime movie network", "lifetime movies", "hbo", "cinemax", "showtime",
    "starz", "starz encore", "mgm", "the movie channel", "flix", "sony movies", "great american family"]],
  ["Sports", ["espn", "espn2", "espnu", "espnews", "sec network", "acc network", "big ten network", "btn", "fs1", "fs2",
    "fox sports 1", "fox sports 2", "nfl network", "nba tv", "mlb network", "nhl network", "golf channel", "golf", "tennis channel",
    "cbs sports network", "cbssn", "nbc sports", "fox soccer plus", "bein sports"]],
  ["News", ["cnn", "hln", "msnbc", "ms now", "fox news", "fox news channel", "fox business", "fox business network", "cnbc", "newsmax",
    "newsnation", "bloomberg", "bloomberg tv", "cbs news", "abc news live", "nbc news now", "bbc news", "the weather channel", "weather channel", "c span", "cspan"]],
  ["Kids & Family", ["disney channel", "disney junior", "disney xd", "nickelodeon", "nick", "nick jr", "nicktoons", "teennick", "cartoon network",
    "boomerang", "universal kids", "pbs kids", "baby first", "babyfirst", "discovery family"]],
  ["Documentary & Learning", ["discovery", "discovery channel", "history", "history channel", "nat geo", "natgeo", "national geographic", "nat geo wild", "natgeowild",
    "smithsonian channel", "science", "science channel", "animal planet", "american heroes channel", "ahc"]],
  ["Lifestyle", ["tlc", "hgtv", "food network", "travel channel", "cooking channel", "magnolia network", "diy", "destination america", "outdoor channel"]],
  ["Spanish", ["espn deportes", "fox deportes", "tudn", "univision deportes", "galavision", "cnn en espanol", "discovery en espanol",
    "history en espanol", "nat geo mundo", "cine latino", "cinelatino", "tv azteca", "azteca america", "estrella tv"]],
  ["Classic TV", ["tv land", "metv", "me tv", "cozi", "cozi tv", "antenna tv", "catchy comedy", "heroes icons", "h i"]],
];
// Playlist group titles that say nothing about content (quality tags, catch-alls): never made into groups
const GENERIC_PLAYLIST = /^(undefined|none|other|others|misc|miscellaneous|all|channels?|general|default|uncategori[sz]ed|unknown|live|live tv|tv|fast|free|hd|sd|fhd|uhd|4k|8k|hevc|h\.?26[45]|1080p?|720p?|backup)$/i;
const META = /([.^$*+?{}\[\]\\|()])/g;
const escapeTerm = t => t.replace(META, "\\$1");

// A term as a regex fragment: /like this/ is a pattern, anything else is literal text
function termFrag(t) { t = String(t); return t.length > 2 && t.startsWith("/") && t.endsWith("/") ? t.slice(1, -1) : escapeTerm(t); }
function termsSource(mode, terms) {
  const body = terms.filter(t => String(t).trim()).map(termFrag).join("|");
  if (!body) return null;
  return ({ word: "\\b(%s)(?![a-z])", prefix: "\\b(%s)", exact: "^(%s)$" }[mode] || "%s").replace("%s", () => body);
}
// A term the rule can't use (a /pattern/ that isn't a valid regular expression), so the editor can flag it.
// Test the /pattern/ body on its own before wrapping in termsSource: an unclosed "[" like /[broken/ would
// otherwise be closed by (?![a-z]) in word mode and silently turn into a catch-all character class.
function badTerm(mode, t) {
  t = String(t ?? "");
  if (t.length > 2 && t.startsWith("/") && t.endsWith("/")) {
    try { new RegExp(t.slice(1, -1), "i"); } catch { return true; }
  }
  try { const x = termsSource(mode, [t]); return !!x && !new RegExp(x, "i"); } catch { return true; }
}
function compileTerms(mode, terms) {
  const good = (terms || []).filter(t => String(t).trim() && !badTerm(mode, t));
  const src = good.length ? termsSource(mode, good) : "";
  if (!src) return null;
  try { return new RegExp(src, "i"); } catch { return null; }
}
function splitAlts(body) {
  const out = []; let depth = 0, cls = false, cur = "";
  for (let i = 0; i < body.length; i++) {
    const ch = body[i];
    if (ch === "\\" && i + 1 < body.length) { cur += body.slice(i, i + 2); i++; continue; }
    if (ch === "[") cls = true; else if (ch === "]") cls = false;
    else if (!cls && ch === "(") depth++; else if (!cls && ch === ")") depth--;
    if (ch === "|" && depth === 0 && !cls) { out.push(cur); cur = ""; } else cur += ch;
  }
  out.push(cur);
  return out;
}
// One of the built-in patterns as {mode, terms} that compile back to the same pattern
function patternTerms(p) {
  let mode = "contains", body = p;
  for (const [m, rx] of [["word", /^\\b\((.*)\)\(\?!\[a-z\]\)$/s], ["prefix", /^\\b\((.*)\)$/s], ["exact", /^\^\((.*)\)\$$/s]]) {
    const r = rx.exec(p); if (r) { mode = m; body = r[1]; break; }
  }
  const terms = splitAlts(body).map(a => { const plain = a.replace(/\\(.)/g, "$1"); return escapeTerm(plain) === a ? plain : "/" + a + "/"; });
  return { mode, terms };
}
const seedHash = r => sha1(pyDumps([r.mode, r.terms])).slice(0, 10);
function makeSeedRules() {
  const seeds = [{ kind: "networks", type: "Locals", ...patternTerms(NETWORK_RE) }];
  for (const [t, names] of KNOWN_CHANNELS) seeds.push({ kind: "channel", type: t, mode: "exact", terms: names });
  for (const [t, rx] of TYPE_RULES) seeds.push({ kind: "names", type: t, ...patternTerms(rx), ...(t === "Entertainment" ? { antenna: false } : {}) });
  for (const [t, rx] of GENRE_RULES) seeds.push({ kind: "playlist", type: t, ...patternTerms(rx) });
  for (const [t, rx] of GUIDE_RULES) seeds.push({ kind: "guide", type: t, ...patternTerms(rx), ...(t === "Movies" || t === "Sports" ? { outright: true } : {}) });
  seeds.push({ kind: "language", type: "Spanish", mode: "exact", terms: ["es"] });
  for (const [t, words] of [["News", ["news"]], ["Sports", ["sport"]], ["Movies", ["movie", "film"]], ["Kids & Family", ["kid", "child", "family", "animation"]], ["Music", ["music"]]])
    seeds.push({ kind: "categories", type: t, mode: "contains", terms: words });
  seeds.forEach((r, i) => { r.default = `${r.kind}:${r.type}`; r.seed = i; });
  // the seeded rules must file exactly like the tables they came from
  const src = { "networks:Locals": NETWORK_RE };
  for (const [t, rx] of TYPE_RULES) src[`names:${t}`] = rx;
  for (const [t, rx] of GENRE_RULES) src[`playlist:${t}`] = rx;
  for (const [t, rx] of GUIDE_RULES) src[`guide:${t}`] = rx;
  for (const r of seeds) if (src[r.default] && termsSource(r.mode, r.terms) !== src[r.default]) throw new Error("seed rule doesn't match its table: " + r.default);
  return seeds;
}
const SEED_RULES = makeSeedRules();
const SEED_BY_KEY = Object.fromEntries(SEED_RULES.map(r => [r.default, r]));

// Custom conditions: field → [label for "why", test]
function guideShare(c, text) {
  const g = c.guide || {}, tot = g.total || 0;
  if (!tot) return 0;
  let s = 0; for (const [k, v] of Object.entries(g.cats || {})) if (k.toLowerCase().includes(text.toLowerCase())) s += v;
  return s / tot;
}
const yes = v => !["no", "false", "0"].includes(String(v).toLowerCase());
const pyFloat = v => { const s = String(v).trim(); const f = Number(s); if (s === "" || Number.isNaN(f)) throw new Error("not a number: " + v); return f; };
const affiliateOf = c => jstr(first(c.raw?.Affiliate, c.raw?.affiliate, c.raw?.AffiliateName, ""));
// A condition left blank matches nothing (an empty "contains" would otherwise match every channel)
const filled = v => String(v ?? "").trim() !== "";

// How a text condition compares its value, in the words a person would use. Upper and lower case never matter,
// and runs of spaces count as one. "matches" is the simple pattern most people know: * for anything, ? for one
// character, matched against the whole text (ESPN* is "starts with ESPN"). "regex" is a JavaScript regular
// expression for those who know them, found anywhere in the text.
const TEXT_HOW = {
  contains: "contains",
  word: "has the word",
  starts: "starts with",
  exact: "is exactly",
  wildcard: "matches",
  regex: "matches regex",
};
const TEXT_HOW_NOT = {
  contains: "doesn't contain",
  word: "doesn't have the word",
  starts: "doesn't start with",
  exact: "isn't",
  wildcard: "doesn't match",
  regex: "doesn't match regex",
};
const squash = t => String(t ?? "").toLowerCase().replace(/\s+/g, " ").trim();
function textMatcher(how, value) {
  const v = squash(value);
  if (!v) return null;
  if (how === "regex") {
    try { const rx = new RegExp(String(value).trim(), "i"); return t => rx.test(t); } catch { return null; }
  }
  if (how === "exact") return t => squash(t) === v;
  if (how === "starts") return t => squash(t).startsWith(v);
  if (how === "word") { const rx = new RegExp(`(?<![a-z0-9])${escapeTerm(v)}(?![a-z0-9])`, "i"); return t => rx.test(squash(t)); }
  if (how === "wildcard") {
    const rx = new RegExp("^" + v.split(/([*?])/).map(p => p === "*" ? ".*" : p === "?" ? "." : escapeTerm(p)).join("") + "$", "i");
    return t => rx.test(squash(t));
  }
  return t => squash(t).includes(v);
}
// A text condition matches when any one of the channel's texts for it does (its name or its call sign, say), so
// "is exactly CNN" means the name or the call sign is CNN.
const textCond = texts => (c, v, x, how) => {
  const m = textMatcher(how in TEXT_HOW ? how : "contains", v);
  return !!m && texts(c).some(t => t != null && t !== "" && m(String(t)));
};
const TEXT_FIELDS = new Set(["name", "playlist", "category", "affiliate"]);
const COND_FIELDS = {
  name: ["name", textCond(c => [c.name, c.callsign])],
  source: ["source is", (c, v) => c.deviceId === v],
  playlist: ["playlist group", textCond(c => [c.m3uGroup, ...String(c.m3uGenres ?? "").split(/[;,]/).map(s => s.trim())])],
  guide: ["guide airs", (c, v, x) => filled(v) && guideShare(c, v) * 100 >= pyFloat(truthy(x) ? x : 50)],
  station: ["Gracenote ID is", (c, v) => String(v).split(",").map(s => s.trim()).filter(Boolean).includes(jstr(c.raw?.Station))],
  number: ["channel number between", (c, v, x) => (filled(v) || filled(x)) && (filled(v) ? numVal(v) : -1e18) <= numVal(c.number) && numVal(c.number) <= (filled(x) ? numVal(x) : 1e18)],
  antenna: ["antenna channel", (c, v) => !!c.hdhr === yes(v)],
  affiliate: ["affiliate", textCond(c => [affiliateOf(c)])],
  hd: ["HD", (c, v) => truthy(c.hd) === yes(v)],
  category: ["DVR category", textCond(c => (c.categories || []).map(jstr))],
};
// Test one condition on a channel: its field's test, its "how" for text fields, turned round by "not". A blank
// condition matches nothing either way, so an unfinished "not" doesn't match every channel.
function condMatches(c, cd) {
  const f = cd.field, v = String(cd.value ?? "");
  if (!(f in COND_FIELDS)) return false;
  if (!["antenna", "hd", "number", "source"].includes(f) && !filled(v)) return false;
  if (f === "number" && !filled(v) && !filled(cd.value2)) return false;
  const hit = !!COND_FIELDS[f][1](c, v, cd.value2, cd.how);
  return cd.not ? !hit : hit;
}
function condText(cd, namesOfSources = null) {
  const f = cd.field; let v = cd.value ?? ""; const x = cd.value2 ?? "";
  const not = cd.not ? "not " : "";
  if (f === "guide") return `${not}guide airs ${truthy(x) ? x : 50}%+ “${v}”`;
  if (f === "number") return `${not}channel number ${truthy(v) ? v : "…"}–${truthy(x) ? x : "…"}`;
  if (f === "antenna" || f === "hd") return (yes(v) !== !cd.not ? "not " : "") + COND_FIELDS[f][0];
  if (f === "source" && namesOfSources) v = namesOfSources[v] ?? v;
  if (TEXT_FIELDS.has(f)) {
    const how = cd.how in TEXT_HOW ? cd.how : "contains";
    return `${COND_FIELDS[f][0]} ${(cd.not ? TEXT_HOW_NOT : TEXT_HOW)[how]} “${v}”`;
  }
  return `${not}${(COND_FIELDS[f] || [f])[0]} “${v}”`;
}

class Rules {
  // layout.rules compiled for matching. Order within each kind: your own rules first (in board order of their
  // groups, then list order), then the default rules in their built-in order.
  constructor(L, devices = []) {
    this.L = L;
    this.vague = new Set(); // "deviceId\u0000group title": a label every channel of a source has, not a category
    this.groupIds = L.groups.map(g => g.id);
    this.srcNames = Object.fromEntries(devices.map(d => [d.DeviceID, d.FriendlyName || d.DeviceID]));
    const pos = new Map(this.groupIds.map((g, i) => [g, i]));
    const byKind = Object.fromEntries(RULE_KINDS.map(k => [k, []]));
    (L.rules || []).forEach((r, i) => {
      if (!pos.has(r.group) || !byKind[r.kind] || r.off) return;
      const order = r.default ? [1, r.seed || 0, 0] : [0, pos.get(r.group), i];
      const terms = r.kind === "channel" ? (r.terms || []).map(t => /^\/.+\/$/.test(String(t)) ? t : chanName(t)) : (r.terms || []);
      const item = { ...r, _order: order, _rx: r.kind === "custom" ? null : compileTerms(r.mode || "word", terms) };
      if (r.kind === "custom" || item._rx) byKind[r.kind].push(item);
    });
    for (const k in byKind) sortBy(byKind[k], r => r._order);
    this.k = byKind;
    this.antennaGroup = pos.has(L.antennaGroup) ? L.antennaGroup : null;
  }
  first(kind, text, flt = {}) {
    for (const r of this.k[kind]) {
      if (Object.entries(flt).some(([f, v]) => (f in r ? r[f] : true) !== v)) continue;
      const m = r._rx.exec(text);
      if (m) return [r, m];
    }
    return [null, null];
  }
  custom(c) {
    for (const r of this.k.custom) {
      const conds = (r.conds || []).filter(cd => cd.field in COND_FIELDS);
      if (!conds.length) continue;
      const test = cd => condMatches(c, cd);
      let ok;
      try { ok = r.when === "any" ? conds.some(test) : conds.every(test); } catch { ok = false; }
      if (ok) return [r, conds.map(cd => condText(cd, this.srcNames)).join(r.when === "any" ? " or " : " and ")];
    }
    return [null, null];
  }
  // The group this channel's guide content points to, and its share of the guide window (GUIDE_HOURS)
  guideType(c) {
    const g = c.guide;
    if (!g || !g.total) return null;
    const total = g.total;
    // language rules: the rule's own match (its mode: is exactly / contains…) against each guide language code
    for (const r of this.k.language) {
      let sec = 0;
      for (const [lang, s] of Object.entries(g.langs || {})) if (r._rx.test(lang.toLowerCase())) sec += s;
      const share = Math.min(1, sec / total);
      if (share >= 0.5) return { gid: r.group, share };
    }
    const rules = this.k.guide, score = new Map(), order = new Map();
    rules.forEach((r, i) => { if (!order.has(r.group)) order.set(r.group, i); });
    for (const [cat, sec] of Object.entries(g.cats || {})) {
      if (GUIDE_SKIP.test(cat)) continue;
      const r = rules.find(r => r._rx.test(cat));
      if (r) score.set(r.group, Math.max(score.get(r.group) || 0, 0) + sec);
    }
    // a programme listed under two categories of one group counts twice in the totals, so shares are capped at 100%
    for (const r of rules) if (r.outright && (score.get(r.group) || 0) / total >= 0.5) return { gid: r.group, share: Math.min(1, score.get(r.group) / total) };
    if (!score.size) return null;
    const [gid, sec] = sortBy([...score.entries()], kv => [-kv[1], order.has(kv[0]) ? order.get(kv[0]) : 1e9])[0];
    const share = Math.min(1, sec / total);
    return share >= 0.35 ? { gid, share } : null;
  }
  mapLabel(text) {
    if (!truthy(text)) return [null, null];
    for (const part of String(text).split(/[;|,/]/).map(x => x.trim()).filter(Boolean)) {
      const [r, m] = this.first("playlist", part);
      if (r) return [r, m];
    }
    return [null, null];
  }
  // Where the rules put this channel: [{gid} or {name: new group}, why], or null
  guess(c, asIs = false) {
    const G = (gid, why) => [{ gid }, why];
    let [r, why] = this.custom(c), m;
    if (r) return G(r.group, `your rule for “${this.gname(r.group)}”: ${why}`);
    const hay = `${c.name} ${c.callsign}`;
    const known = c.affiliate && c.affiliate !== "Independent" ? c.affiliate : ""; // from the DVR's station list
    if (c.hdhr) {
      const aff = String(first(c.raw?.Affiliate, c.raw?.affiliate, c.raw?.AffiliateName, known, "") || "").trim();
      if (aff) {
        [r, m] = this.first("networks", aff); if (r) return G(r.group, `antenna: ${aff} affiliate`);
        [r, m] = this.first("names", aff, { antenna: true }); if (r) return G(r.group, `antenna: ${aff} network`);
        if (/N$/i.test(aff)) { [r, m] = this.first("names", aff.slice(0, -1), { antenna: true }); if (r) return G(r.group, `antenna: ${aff} network`); } // METVN → MeTV
      }
      [r, m] = this.first("names", hay, { antenna: true }); if (r) return G(r.group, `antenna, name matches “${m[0]}”`);
      [r, m] = this.first("networks", hay); if (r) return G(r.group, `antenna: ${(m[1] ?? m[0]).toUpperCase()} station`);
      // a station's main channel, or one named by its call sign: a local station (unless its network is known to be
      // something else), before what it happens to air decides
      // (except a station that clearly airs sports or movies, e.g. a sports network on a .1: those rules win outright)
      const gt = this.guideType(c);
      const outright = gt && gt.share >= 0.55 && this.k.guide.some(r => r.group === gt.gid && r.outright);
      if (this.antennaGroup && !aff && !outright && (/\.1$/.test(c.number) || CALL_SIGN.test(String(c.name).trim())))
        return G(this.antennaGroup, /\.1$/.test(c.number) ? "antenna: a station's main channel" : "antenna: named by its call sign");
      if (gt && gt.share >= 0.55) return G(gt.gid, `antenna, guide data: ${pyRound(100 * gt.share)}% of the next ${GUIDE_HOURS / 24} days`);
      if (this.antennaGroup) return G(this.antennaGroup, "antenna channel, no network or content match");
      return null;
    }
    if (known && c.ota) { // a local station carried by another source (e.g. YouTube TV's local CBS)
      [r, m] = this.first("networks", known); if (r) return G(r.group, `local ${known} station`);
    }
    [r, m] = this.first("channel", chanName(c.name)); if (r) return G(r.group, `known network “${c.name}”`);
    const grp = c.m3uGroup || "", gen = c.m3uGenres || "";
    if (grp || gen) {
      if (asIs && grp) return [{ name: firstGroup(grp) }, `M3U group “${grp}”`];
      [r, m] = this.mapLabel(grp);
      const byGroup = !!r;
      if (!r) [r, m] = this.mapLabel(gen);
      if (r) return G(r.group, byGroup ? `M3U group “${grp}”` : `M3U genres “${gen}”`);
      if (grp && this.L.playlistGroups !== false && !GENERIC_PLAYLIST.test(firstGroup(grp).trim()) && !this.vague.has(c.deviceId + "\u0000" + grp))
        return [{ name: firstGroup(grp) }, `M3U group “${grp}”`];
    }
    // the guide decides when one kind of programme clearly dominates; a mixed schedule only as a last resort
    const gt = this.guideType(c), gwhy = gt && `guide data: ${pyRound(100 * gt.share)}% of the next ${GUIDE_HOURS / 24} days`;
    if (gt && gt.share >= 0.5) return G(gt.gid, gwhy);
    const cats = (c.categories || []).map(jstr).join(" ").toLowerCase();
    if (cats) { [r, m] = this.first("categories", cats); if (r) return G(r.group, "channel categories from the DVR"); }
    [r, m] = this.first("names", hay);
    if (r) return G(r.group, `name matches “${m[0]}”`);
    if (gt) return G(gt.gid, gwhy);
    return null;
  }
  gname(gid) { return (this.L.groups.find(g => g.id === gid) || { name: "?" }).name; }
}

const seedCopy = (s, gid) => { const { type, ...rest } = s; return { ...clone(rest), id: newId(), group: gid, hash: seedHash(s) }; };
// Give a layout the default rules (new layouts, and layouts from before rules existed), and keep unedited
// default rules in step with the current defaults.
function seedLayoutRules(L) {
  const groups = L.groups, byId = new Map(groups.map(g => [g.id, g]));
  if (!Array.isArray(L.rules)) {
    const tg = L.typeGroups || {};
    const gidFor = t => {
      if (byId.has(tg[t])) return tg[t];
      const want = (TYPE_DEFAULT_NAMES[t] || t).toLowerCase();
      return (groups.find(g => [t.toLowerCase(), want].includes(g.name.toLowerCase())) || {}).id || null;
    };
    L.rules = [];
    for (const s of SEED_RULES) {
      const gid = gidFor(s.type);
      if (gid) { const g = byId.get(gid); if (!("defaultType" in g)) g.defaultType = s.type; L.rules.push(seedCopy(s, gid)); }
    }
    if (!("antennaGroup" in L)) L.antennaGroup = gidFor("Locals");
  }
  // Default rules added in a later version reach existing layouts once (seedsSeen); one you deleted stays deleted
  if (!Array.isArray(L.seedsSeen)) L.seedsSeen = SEED_RULES.filter(s => s.kind !== "channel").map(s => s.default);
  for (const s of SEED_RULES) {
    if (L.seedsSeen.includes(s.default)) continue;
    L.seedsSeen.push(s.default);
    const g = groups.find(g => g.defaultType === s.type);
    if (g && !L.rules.some(r => r.default === s.default)) L.rules.push(seedCopy(s, g.id));
  }
  L.rules = L.rules.filter(r => byId.has(r.group)); // a deleted group takes its rules with it
  if (!byId.has(L.antennaGroup)) L.antennaGroup = null;
  for (const r of L.rules) {
    const s = SEED_BY_KEY[r.default || ""];
    if (!s) continue;
    r.seed = s.seed;
    if (!r.edited) { // unedited: follow the current defaults
      r.mode = s.mode; r.terms = [...s.terms]; r.hash = seedHash(s);
      for (const f of ["antenna", "outright"]) if (f in s) r[f] = s[f];
    }
    r.newerDefault = !!(r.edited && r.hash !== seedHash(s));
  }
  return L;
}
// The default rules a group started with (Rules… → Restore defaults)
function defaultRulesFor(gid, L) {
  const g = L.groups.find(g => g.id === gid), t = g && g.defaultType;
  return SEED_RULES.filter(s => t && s.type === t).map(s => seedCopy(s, gid));
}

// ---------------------------------------------------------------- Playlists (M3U)
// key="value", or key='value' as some playlist generators write it
const ATTR_RE = /([A-Za-z0-9_-]+)=(?:"([^"]*)"|'([^']*)')/g;
// Every #EXTINF entry: {name, id, tvgId, number, tvgName, station, description, group, genres}
function parseM3u(text) {
  const out = [];
  for (let line of String(text || "").split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/)) {
    line = line.trim();
    if (!line.toUpperCase().startsWith("#EXTINF")) continue;
    const attrs = {};
    for (const m of line.matchAll(ATTR_RE)) attrs[m[1].toLowerCase()] = m[2] ?? m[3];
    const rest = line.replace(ATTR_RE, "");
    const name = rest.includes(",") ? rest.slice(rest.indexOf(",") + 1).trim() : "";
    out.push({
      name: name || attrs["tvg-name"] || "",
      id: attrs["channel-id"] || attrs["tvg-id"] || "",
      tvgId: attrs["tvg-id"] || "",
      number: attrs["channel-number"] || attrs["tvg-chno"] || "",
      tvgName: attrs["tvg-name"] || "",
      station: attrs["tvc-guide-stationid"] || "",
      description: attrs["tvg-description"] || attrs["tvc-guide-description"] || "",
      group: attrs["group-title"] || "",
      genres: [attrs["tvc-guide-genres"] || "", attrs["tvc-guide-categories"] || "", attrs["tvc-guide-tags"] || ""].filter(Boolean).join(","),
    });
  }
  return out;
}
function* walkStrings(obj, key = "") {
  if (Array.isArray(obj)) { for (const v of obj) yield* walkStrings(v, key); }
  else if (obj && typeof obj === "object") { for (const [k, v] of Object.entries(obj)) yield* walkStrings(v, k); }
  else if (typeof obj === "string") yield [key, obj];
}
const errText = e => (e && (e.message || String(e))) || "error";
// The playlist behind an M3U source: the source's saved config on the DVR (pasted text or URL), then the DVR's
// own export of that source. → {entries, origin, notes}
async function m3uForDevice(io, deviceId) {
  const notes = [], name = deviceId.toUpperCase().startsWith("M3U-") ? deviceId.slice(4) : deviceId, configs = [];
  try { configs.push(JSON.parse(await io.text(`/providers/m3u/sources/${quote(name)}`, { timeout: 10 }))); }
  catch (e) {
    notes.push(`source config: ${errText(e)}`);
    try {
      const all = JSON.parse(await io.text("/providers/m3u/sources", { timeout: 10 }));
      const items = all && typeof all === "object" && !Array.isArray(all) ? Object.values(all) : (all || []);
      for (const it of items) if (it && typeof it === "object" && !Array.isArray(it) && JSON.stringify(it).toLowerCase().includes(name.toLowerCase())) configs.push(it);
    } catch (e2) { notes.push(`source list: ${errText(e2)}`); }
  }
  for (const cfg of configs) {
    const strings = [...walkStrings(cfg)];
    for (const [, v] of strings) if (v.includes("#EXTINF")) { const entries = parseM3u(v); if (entries.length) return { entries, origin: "pasted playlist in DVR source settings", notes }; }
    for (const [k, v] of strings) {
      if (/^https?:\/\//.test(v) && (["url", "source", "m3u", "playlist", "m3uurl"].includes(k.toLowerCase()) || /\.m3u8?($|\?)|m3u|playlist/i.test(v))) {
        try { const entries = parseM3u(await io.text(v)); if (entries.length) return { entries, origin: "source playlist URL", notes }; }
        catch (e) { notes.push(`playlist URL: ${errText(e)}`); }
      }
    }
    if (!strings.length) notes.push("source config was empty");
  }
  try { const entries = parseM3u(await io.text(`/devices/${quote(deviceId)}/channels.m3u`)); if (entries.length) return { entries, origin: "DVR export", notes }; }
  catch (e) { notes.push(`DVR export: ${errText(e)}`); }
  return { entries: [], origin: null, notes };
}

// ---------------------------------------------------------------- Guide (Gracenote) profiling
// What each channel airs over the guide window, as seconds per category: [{keys, total, cats, langs, airs}]
const XML_ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };
const unxml = s => String(s).replace(/&(#x[0-9a-f]+|#\d+|amp|lt|gt|quot|apos);/gi, (m, e) =>
  e[0] === "#" ? String.fromCodePoint(e[1].toLowerCase() === "x" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10)) : XML_ENT[e.toLowerCase()]);
const xmlAttrs = s => { const a = {}; for (const m of String(s).matchAll(/([\w:-]+)\s*=\s*("([^"]*)"|'([^']*)')/g)) a[m[1]] = unxml(m[3] ?? m[4]); return a; };
// "20250116123000 -0500" → seconds (the offset doesn't matter for durations); impossible dates are rejected
// XMLTV time "20261203190000 -0500" → Unix seconds. The offset counts: without it, a programme that spans a clock
// change would come out an hour long or short.
const xmltvTime = t => {
  const m = /^(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)(?:\s*([+-])(\d\d):?(\d\d))?/.exec(String(t || "").trim());
  if (!m) return null;
  const [y, mo, d, h, mi, s] = m.slice(1, 7).map(Number), ms = Date.UTC(y, mo - 1, d, h, mi, Math.min(s, 59));
  const back = new Date(ms);
  if (mo < 1 || mo > 12 || h > 23 || mi > 59 || s > 61 || back.getUTCDate() !== d || back.getUTCMonth() !== mo - 1) return null;
  const off = m[7] ? (m[7] === "-" ? -1 : 1) * (Number(m[8]) * 3600 + Number(m[9]) * 60) : 0;
  return ms / 1000 + Math.max(0, s - 59) - off;
};
function profilesFromXmltv(text) {
  const chans = new Map();
  for (const m of text.matchAll(/<channel\b([^>]*?)(\/>|>([\s\S]*?)<\/channel>)/g)) {
    const cid = xmlAttrs(m[1]).id || "";
    const keys = new Set([cid]);
    for (const d of (m[3] || "").matchAll(/<display-name\b[^>]*>([\s\S]*?)<\/display-name>/g)) keys.add(unxml(d[1]).trim());
    chans.set(cid, { keys: [...keys].filter(Boolean).sort(), total: 0, cats: {}, langs: {}, airs: [] });
  }
  for (const m of text.matchAll(/<programme\b([^>]*?)(\/>|>([\s\S]*?)<\/programme>)/g)) {
    const a = xmlAttrs(m[1]), c = chans.get(a.channel || "");
    if (!c) continue;
    const s = xmltvTime(a.start), e = xmltvTime(a.stop), body = m[3] || "";
    const dur = s && e && e > s ? e - s : 1800;
    c.total += dur;
    const cats = new Set([...body.matchAll(/<category\b[^>]*>([\s\S]*?)<\/category>/g)].map(x => unxml(x[1]).trim()));
    for (const cat of cats) if (cat) c.cats[cat] = (c.cats[cat] || 0) + dur;
    const t = /<title\b([^>]*)>([\s\S]*?)<\/title>/.exec(body), lang = t ? (xmlAttrs(t[1]).lang || "") : "";
    if (t && s && c.airs.length < 48) c.airs.push([s, unxml(t[2]).trim()]); // what airs when: shown on the channel's card, and compared to confirm name-only duplicates
    const lg = lang.slice(0, 2).toLowerCase();
    if (lg) c.langs[lg] = (c.langs[lg] || 0) + dur;
  }
  return [...chans.values()].filter(c => c.total);
}
function profilesFromJson(data) {
  const out = [];
  const visit = node => {
    if (Array.isArray(node)) { node.forEach(visit); return; }
    if (!node || typeof node !== "object") return;
    const airings = node.Airings || node.airings;
    if (Array.isArray(airings)) {
      const ch = node.Channel || node.channel || {};
      const keys = new Set();
      if (ch && typeof ch === "object") for (const k of ["Number", "Station", "ChannelID", "ID", "Name", "CallSign", "Callsign"]) if (ch[k] !== null && ch[k] !== undefined && ch[k] !== "") keys.add(String(ch[k]));
      const prof = { keys: [...keys].sort(), total: 0, cats: {}, langs: {}, airs: [] };
      for (const a of airings) {
        if (!a || typeof a !== "object") continue;
        let dur = Number(a.Duration || 1800); if (Number.isNaN(dur)) dur = 1800;
        prof.total += dur;
        if (!keys.size && a.Channel) prof.keys = [String(a.Channel)];
        if (a.Time && a.Title && prof.airs.length < 48) prof.airs.push([Number(a.Time), String(a.Title).trim()]);
        for (const cat of new Set([...(a.Categories || []), ...(a.Genres || [])])) prof.cats[cat] = (prof.cats[cat] || 0) + dur;
      }
      if (prof.total && prof.keys.length) out.push(prof);
      return;
    }
    Object.values(node).forEach(visit);
  };
  visit(data);
  return out;
}
const guideCache = new Map(); // per io: {at, data} (an hour)
async function guideProfiles(io, hours = GUIDE_HOURS, refresh = false) {
  const key = io.cacheKey || io, hit = guideCache.get(key);
  if (!refresh && hit && Date.now() / 1000 - hit.at < 3600) return hit.data;
  const notes = []; let profiles = [], origin = null;
  try { profiles = profilesFromXmltv(await io.text(`/devices/ANY/guide/xmltv?duration=${hours * 3600}`, { timeout: 300 })); origin = "xmltv"; }
  catch (e) { notes.push(`xmltv: ${errText(e)}`); }
  if (!profiles.length) {
    try { profiles = profilesFromJson(JSON.parse(await io.text(`/devices/ANY/guide?duration=${hours * 3600}`, { timeout: 300 }))); origin = "json"; }
    catch (e) { notes.push(`json: ${errText(e)}`); }
  }
  const data = { profiles, origin, hours, notes };
  if (profiles.length) guideCache.set(key, { at: Date.now() / 1000, data });
  return data;
}
function guideSummary(g) {
  if (!g || !g.total) return "";
  const cats = Object.entries(g.cats || {}).filter(([c]) => !GUIDE_SKIP.test(c));
  sortBy(cats, ([c, v]) => [-v, c.toLowerCase()]);
  return cats.slice(0, 4).map(([c, v]) => `${pyRound(100 * v / g.total)}% ${c}`).join(", ");
}

// ---------------------------------------------------------------- Stations: network affiliations
// The DVR's /dvr/guide/stations lists every station in its guide lineups by Gracenote ID, with the network each
// one is affiliated with ("affiliateCallSign": "CBS"). Only over-the-air lineups count: a station there is a
// local broadcast station, whichever source carries it (antenna, or a TV Everywhere local like YouTube TV's).
// Every station also brings its guide logo, for channels whose source gives none (TV Everywhere channels often don't).
// → {stationId: {ota?, aff, call, channel, logo}}; only antenna (OTA) lineups set ota and the affiliation.
function stationTable(guideStations) {
  const t = {};
  for (const [lineup, sts] of Object.entries(guideStations || {})) {
    if (!sts || typeof sts !== "object") continue;
    const ota = /OTA/i.test(lineup);
    for (const [id, s] of Object.entries(sts)) {
      if (!s || typeof s !== "object") continue;
      const logo = (s.preferredImage && s.preferredImage.uri) || "";
      if (ota) t[id] = { ota: true, aff: s.affiliateCallSign || (s.affiliateId === "Independent" ? "Independent" : ""), call: s.callSign || "", channel: s.channel || "", logo: logo || (t[id] && t[id].logo) || "" };
      else if (!t[id]) t[id] = { logo };
      else if (!t[id].logo) t[id].logo = logo;
    }
  }
  return t;
}
// A US/Canadian broadcast call sign as a channel name: KCVT-HD, KBXA HD, KQED, WJTX-DT, KZRX-LD
const CALL_SIGN = /^[KWC][A-Z]{2,3}(-?(TV|DT|HD|LD|CD|CA)\d*)?( ?HD)?$/;

// ---------------------------------------------------------------- Snapshot: the DVR's channels
// Every channel on the DVR with what's known about it (playlist groups, guide data). Built on page load,
// Reload channels and each scheduled update; nothing in it is stored, so it can always be rebuilt.
class Snapshot {
  constructor(io) {
    this.io = io; this.guideLoaded = false; this.guideInfo = null; this.m3uSummary = this.refSummary = "";
    this.m3uMisses = []; this.refError = null; this.ch = new Map(); this.hiddenUids = new Set(); this.hiddenKeys = new Set();
    this.offline = {}; this.devices = []; this.prio = {}; this.priorityRaw = {}; this.stackFound = null; this.stations = {};
  }
  log(msg) { if (this.io.log) this.io.log(msg); }
  progress(msg) { if (this.io.progress) this.io.progress(msg); }
  // Channels plus playlist categories and station details (no guide data yet: see loadGuide). With deferExtras the
  // playlists and station details are read after load returns (this.extras resolves when they're in), so the
  // board can show as soon as the channel lists arrive.
  async load(L, { deferExtras = false } = {}) {
    L = L || {};
    const t0 = Date.now(), io = this.io;
    this.timing = {};
    this.progress("Asking the DVR for its sources…");
    this.devices = (await io.json("/devices")) || [];
    this.progress(`Reading channels from ${this.devices.length} source${this.devices.length === 1 ? "" : "s"}…`);
    this.prio = Object.fromEntries(this.devices.map((d, i) => [d.DeviceID, i]));
    this.stackFound = null; this.priorityRaw = {};
    try {
      const st = (await io.json("/settings")) || {};
      for (const [k, v] of Object.entries(st)) {
        const m = /^device\.priority\.(.+)$/.exec(k);
        if (m) { try { this.priorityRaw[m[1]] = pyFloat(v); } catch { /* not a number */ } }
      }
      for (const [k, v] of Object.entries(st))
        if (/stack|merge_mode/i.test(k) && typeof v === "string" && /guide|program|number|channel/i.test(v)) { this.stackFound = { key: k, value: /guide|program/i.test(v) ? "guide" : "number" }; break; }
    } catch { /* settings are optional */ }
    const prevKnown = L.known || [];
    this.ch = new Map(); this.hiddenUids = new Set(); this.hiddenKeys = new Set(); this.offline = {};
    let got = 0;
    const lists = await Promise.all(this.devices.map(d => io.json(`/devices/${quote(d.DeviceID)}/channels`, { timeout: 60 }).catch(() => null)
      .then(l => { got++; this.progress(`Reading channels: ${got} of ${this.devices.length} sources`); return l; })));
    this.devices.forEach((dev, di) => {
      const did = dev.DeviceID, lst = lists[di];
      if (!Array.isArray(lst) || (!lst.length && prevKnown.some(u => u.startsWith(did + "|")))) { this.offline[did] = dev.FriendlyName || did; return; }
      const hd = isHdhr(dev);
      for (const chn of lst) {
        const cid = chn.ID !== null && chn.ID !== undefined ? chn.ID : chn.GuideNumber;
        const uid = `${did}|${jstr(cid)}`, gn = chn.GuideNumber, iid = chn.ID;
        const has = v => v !== null && v !== undefined;
        const key = jstr(hd ? (has(gn) ? gn : iid) : (has(iid) ? iid : gn));
        if (truthy(chn.Hidden)) { // hidden on the DVR = treated as if it doesn't exist
          this.hiddenUids.add(uid);
          for (const v of [key, iid, gn]) if (has(v)) this.hiddenKeys.add(jstr(v));
          continue;
        }
        const cats = first(chn.Categories, chn.Tags, chn.Genres, []);
        const grpKey = ["GroupTitle", "Group", "group", "group-title"].find(k => has(chn[k]));
        const c = {
          uid, key, altKeys: [iid, gn].filter(has).map(jstr),
          number: jstr(gn), raw: chn,
          name: first(chn.GuideName, chn.CallSign, chn.Callsign, chn.Name, jstr(iid)),
          callsign: chn.CallSign || chn.Callsign || "",
          logo: chn.Logo || chn.LogoURL || chn.Image || "",
          hd: truthy(chn.HD), favorite: truthy(chn.Favorite),
          categories: Array.isArray(cats) ? cats : [cats],
          source: dev.FriendlyName || dev.Provider || did, deviceId: did, hdhr: hd,
          m3uGroup: jstr(grpKey ? chn[grpKey] : ""),
          m3uGenres: "", m3uDesc: "", tvgId: "", guide: null,
        };
        c.normName = normName(c.name); // what duplicate matching compares
        this.ch.set(uid, c);
      }
    });
    this.timing.channels = Date.now() - t0;
    this.extras = this.loadExtras(L, t0);
    if (!deferExtras) await this.extras;
    return this;
  }
  // Playlist categories and station details, read side by side
  async loadExtras(L, t0 = Date.now()) {
    const t1 = Date.now();
    await Promise.all([
      (async () => { await this.loadM3u(); if (L.refM3U) await this.loadRef(L.refM3U); this.timing.playlists = Date.now() - t1; })(),
      (async () => { await this.loadStations(); this.timing.stations = Date.now() - t1; })(),
    ]);
    this.log(`Read ${this.ch.size} channels from ${this.devices.length} sources in ${Date.now() - t0} ms`
      + ` (channels ${this.timing.channels} ms, playlists ${this.timing.playlists} ms, station details ${this.timing.stations} ms)`
      + (Object.keys(this.offline).length ? `; offline: ${Object.values(this.offline).join(", ")}` : "")
      + (this.m3uSummary ? `; ${this.m3uSummary}` : "")
      + (this.stackFound ? `; stacking: ${this.stackFound.value} (${this.stackFound.key})` : "; stacking setting not found on the DVR"));
  }
  // Each channel's network affiliation, from the DVR's station list (see stationTable)
  async loadStations() {
    try { this.stations = this.io.stations ? await this.io.stations() : stationTable(await this.io.json("/dvr/guide/stations", { timeout: 60 })); }
    catch { this.stations = {}; }
    for (const c of this.ch.values()) {
      const s = truthy(c.raw.Station) && this.stations[jstr(c.raw.Station)];
      if (s && (s.ota || s.ota === undefined && "aff" in s)) { c.affiliate = s.aff; c.ota = true; }
      if (s && !c.logo && s.logo) { c.logo = s.logo; c.logoFrom = "guide"; } // the source gave none: use the guide's
    }
  }
  applyM3u(entries, scope, stationOnly = false) {
    const idx = new Map();
    const put = (k, e) => { if (k && !k.endsWith(":") && !idx.has(k)) idx.set(k, e); };
    for (const e of entries) {
      put("st:" + (e.station || ""), e); put("id:" + e.id.toLowerCase(), e); put("id:" + e.tvgId.toLowerCase(), e);
      put("num:" + e.number, e); put("name:" + e.name.toLowerCase(), e); put("name:" + e.tvgName.toLowerCase(), e);
    }
    const get = k => k.endsWith(":") ? null : idx.get(k) || null;
    let matched = 0, withGroup = 0;
    for (const c of this.ch.values()) {
      if (!scope(c)) continue;
      const r = c.raw;
      let e = get("st:" + jstr(r.Station));
      if (!stationOnly) e = e || get("id:" + jstr(r.ID).toLowerCase()) || get("id:" + jstr(r.Station).toLowerCase())
        || get("num:" + c.number) || get("name:" + c.name.toLowerCase()) || get("name:" + c.callsign.toLowerCase());
      if (!e) continue;
      matched++;
      if (e.group) c.m3uGroup = e.group;
      if (e.tvgId && !stationOnly) c.tvgId = e.tvgId;
      if (e.description && !c.m3uDesc) c.m3uDesc = e.description;
      if (e.genres) c.m3uGenres = e.genres;
      if (c.m3uGroup || c.m3uGenres) withGroup++;
    }
    return [matched, withGroup];
  }
  async loadM3u() {
    const devs = this.devices.filter(isM3u);
    let got = 0;
    if (devs.length) this.progress(`${this.ch.size} channels · reading ${devs.length} playlist${devs.length === 1 ? "" : "s"} for their categories…`);
    const res = await Promise.all(devs.map(d => (this.io.m3u ? this.io.m3u(d.DeviceID) : m3uForDevice(this.io, d.DeviceID)).then(r => r.entries).catch(() => [])
      .then(e => { got++; this.progress(`${this.ch.size} channels · playlists ${got} of ${devs.length}`); return e; })));
    let withGroup = 0; const misses = [];
    devs.forEach((d, i) => {
      const did = d.DeviceID, entries = res[i] || [];
      if (!entries.length) { misses.push(d.FriendlyName || did); return; }
      withGroup += this.applyM3u(entries, c => c.deviceId === did)[1];
      // same Gracenote station on another source (e.g. native TVE) → borrow the category
      this.applyM3u(entries.filter(e => e.station), c => !c.hdhr && c.deviceId !== did && !c.m3uGroup && !c.m3uGenres, true);
    });
    this.m3uSummary = (devs.length ? `Read M3U groups for ${withGroup} channel${withGroup === 1 ? "" : "s"}` : "") + (misses.length ? ` · couldn't read: ${misses.join(", ")}` : "");
    this.m3uMisses = misses;
  }
  // A category playlist (e.g. a FastChannels feed): labels channels that have no group yet, by Gracenote ID, then name
  async loadRef(url) {
    let entries;
    try { entries = parseM3u(await this.io.text(url, { timeout: 60 })); }
    catch (e) { this.refSummary = ""; this.refError = errText(e); return false; }
    const scope = c => !c.hdhr && !c.m3uGroup && !c.m3uGenres;
    const bySt = this.applyM3u(entries.filter(e => e.station), scope, true)[1];
    const byName = this.applyM3u(entries.map(e => ({ ...e, id: "", tvgId: "", number: "", station: "" })), scope)[1];
    this.refSummary = `Category playlist: labelled ${bySt} channels by Gracenote ID, ${byName} by name`;
    this.refError = null;
    return true;
  }
  // A playlist file read in the page (Sources… → Advanced): groups for non-antenna channels
  importM3u(entries) { return this.applyM3u(entries, c => !c.hdhr); }
  // Profile every channel from the DVR's Gracenote guide data (what it airs over the next few days)
  async loadGuide(refresh = false) {
    if (this.guideLoaded && !refresh) return this.guideInfo;
    if (this._guideP && !refresh) return this._guideP;
    this._guideP = (async () => {
      let profiles, r;
      try {
        const t0 = Date.now();
        r = await (this.io.guide ? this.io.guide(refresh) : guideProfiles(this.io, GUIDE_HOURS, refresh));
        profiles = r.profiles || [];
        if (this.timing) this.timing.guide = Date.now() - t0;
        this.log(`Guide data: ${profiles.length} stations read in ${Date.now() - t0} ms` + (!profiles.length ? ` (${(r.notes || []).join("; ").slice(0, 300)})` : ""));
      } catch (e) { profiles = []; r = { notes: [errText(e)] }; this.log(`Guide data couldn't be read: ${errText(e)}`); }
      const idx = new Map();
      for (const p of profiles) for (const k of p.keys) { const kk = String(k).toLowerCase(); if (kk && !idx.has(kk)) idx.set(kk, p); }
      const best = new Map();
      for (const c of this.ch.values()) {
        const rr = c.raw;
        c.guide = null;
        for (const v of [rr.Station, rr.ID, c.number, c.callsign, c.name])
          if (v !== null && v !== undefined && v !== "" && idx.has(jstr(v).toLowerCase())) { c.guide = idx.get(jstr(v).toLowerCase()); break; }
        const st = rr.Station;
        if (truthy(st) && c.guide && (!best.has(st) || c.guide.total > best.get(st).total)) best.set(st, c.guide);
      }
      let n = 0;
      for (const c of this.ch.values()) {
        const st = c.raw.Station;
        if (truthy(st) && best.has(st)) c.guide = best.get(st); // same Gracenote ID = same schedule: the most complete listing
        if (c.guide) n++;
      }
      this.guideLoaded = true;
      this.guideInfo = { available: profiles.length > 0, withListings: n, notes: r.notes || [] };
      this._guideP = null;
      return this.guideInfo;
    })();
    return this._guideP;
  }
  channelJson(c) { const { stackOf, ...out } = c; out.guideSummary = guideSummary(c.guide); return out; }
  // What changes when playlists or guide data are (re)read: per channel
  derivedJson() {
    const out = {};
    for (const [u, c] of this.ch) out[u] = { m3uGroup: c.m3uGroup, m3uGenres: c.m3uGenres, m3uDesc: c.m3uDesc, tvgId: c.tvgId, guide: c.guide, guideSummary: guideSummary(c.guide),
      affiliate: c.affiliate, ota: c.ota, logo: c.logo, logoFrom: c.logoFrom };
    return out;
  }
  toJSON() {
    return { devices: this.devices, priorityRaw: this.priorityRaw, stackFound: this.stackFound, offline: this.offline,
      hiddenUids: [...this.hiddenUids].sort(), hiddenKeys: [...this.hiddenKeys].sort(), m3uSummary: this.m3uSummary,
      m3uMisses: this.m3uMisses, refSummary: this.refSummary, refError: this.refError, guideLoaded: this.guideLoaded,
      guide: this.guideInfo, channels: [...this.ch.values()].map(c => this.channelJson(c)) };
  }
}

// ---------------------------------------------------------------- Duplicates and stacks
// Which copy of a channel is best: highest-priority source (the DVR's source order), then favorite, HD, lower number
const betterKey = (c, prio) => [c.deviceId in prio ? prio[c.deviceId] : 9999, -(truthy(c.favorite) ? 1 : 0), -(truthy(c.hd) ? 1 : 0), numVal(c.number)];
// Stacks: copies on different sources that Channels merges into one guide entry ("Stack Duplicates"): by channel
// number (same number, not two different Gracenote stations) or by guide data (same Gracenote ID). The best copy
// represents the stack; the others follow it and are never offered as duplicates.
// Duplicates: union-find over shared keys (Gracenote station, tvg-id, normalized name), strongest first; two sets
// with different station IDs are never merged (two CBS affiliates are different channels).
// → {stackOf: {uid: rep}, stackN: {uid: n}, sets: [{uids: [best first...], keeper}]}
// Two channels' guides compared, for a match on name alone: true = they air the same programme at the same time
// (at least once), false = both have guide data and nothing lines up (different channels), null = can't tell
function guideAgree(a, b) {
  const x = a && a.guide && a.guide.airs, y = b && b.guide && b.guide.airs;
  if (!x || !y || x.length < 2 || y.length < 2) return null;
  const at = new Map(y.map(([t, title]) => [Math.round(t / 300), String(title).toLowerCase()]));
  return x.some(([t, title]) => [-1, 0, 1].some(d => at.get(Math.round(t / 300) + d) === String(title).toLowerCase()));
}
// A channel's Gracenote station ID, if it has a real one. Some sources (Pluto, Samsung TV Plus…) put their own
// channel ID in that field ("pluto.5f21…"): that says nothing about which station it is, so it isn't one.
const gnId = c => { const v = truthy(c.raw && c.raw.Station) ? jstr(c.raw.Station) : ""; return /^\d+$/.test(v) ? v : ""; };
function analyzeDups(ch, prio, L, stackFound = null) {
  L = L || {};
  const chs = ch instanceof Map ? [...ch.values()] : Object.values(ch);
  const excl = new Set(L.excludedSources || []), dyn = L.dynamicSources || {};
  const mode = L.stackBy || stackFound || "number";
  let live = chs.filter(c => !excl.has(c.deviceId) && !(c.deviceId in dyn));
  const bk = c => betterKey(c, prio);
  const stackOf = {}, stackN = {}, groups = new Map();
  for (const c of live) {
    const st = truthy(c.raw.Station) ? jstr(c.raw.Station) : "";
    const key = mode === "guide" ? (st ? "g:" + st : null) : (jstr(c.number) ? "n:" + jstr(c.number) : null);
    if (key) { if (!groups.has(key)) groups.set(key, []); groups.get(key).push(c); }
  }
  for (const lst of groups.values()) {
    if (new Set(lst.map(c => c.deviceId)).size < 2) continue;
    if (mode === "number" && new Set(lst.map(gnId).filter(Boolean)).size > 1) continue; // same number, different stations
    sortBy(lst, bk);
    for (const c of lst) { stackN[c.uid] = lst.length; if (c !== lst[0]) stackOf[c.uid] = lst[0].uid; }
  }
  const notDup = new Set(L.notDup || []);
  live = live.filter(c => !notDup.has(c.uid) && !(c.uid in stackOf));
  const parent = new Map(live.map(c => [c.uid, c.uid]));
  const stations = new Map(live.map(c => [c.uid, gnId(c) ? new Set([gnId(c)]) : new Set()]));
  const find = u => { while (parent.get(u) !== u) { parent.set(u, parent.get(parent.get(u))); u = parent.get(u); } return u; };
  const union = (a, b) => {
    const ra = find(a), rb = find(b);
    if (ra === rb) return true;
    const sa = stations.get(ra), sb = stations.get(rb);
    if (sa.size && sb.size && ![...sa].some(x => sb.has(x))) return false; // conflicting station IDs
    parent.set(rb, ra);
    for (const x of sb) sa.add(x);
    return true;
  };
  const keys = c => {
    const out = [];
    if (gnId(c)) out.push("st:" + gnId(c));
    if (c.tvgId) out.push("tv:" + c.tvgId.toLowerCase());
    if (normName(c.name)) out.push("nm:" + normName(c.name));
    return out;
  };
  const byKey = new Map(), byUid = new Map(live.map(c => [c.uid, c]));
  for (const prefix of ["st:", "tv:", "nm:"]) { // strongest evidence first, so station matches form before names bridge them
    for (const c of live) for (const k of keys(c)) {
      if (!k.startsWith(prefix)) continue;
      if (!byKey.has(k)) byKey.set(k, []);
      const prev = byKey.get(k);
      // no station ID, and the name matches several different stations: ambiguous, don't guess
      const distinct = new Set(prev.map(o => [...stations.get(find(o))].sort().join(","))); distinct.delete("");
      if (prefix !== "st:" && !gnId(c) && distinct.size > 1) { prev.push(c.uid); continue; }
      for (const o of prev) {
        // a name alone isn't enough when the guide says otherwise: same name, different programmes = different channels
        if (prefix === "nm:" && guideAgree(c, byUid.get(o)) === false) continue;
        if (union(c.uid, o)) break; // join the first compatible match only
      }
      prev.push(c.uid);
    }
  }
  const sets = new Map();
  for (const c of live) { const r = find(c.uid); if (!sets.has(r)) sets.set(r, []); sets.get(r).push(c); }
  const keep = new Set(L.dupKeep || []), out = [];
  for (const lst of sets.values()) {
    if (new Set(lst.map(c => c.deviceId)).size < 2) continue; // only across different sources
    sortBy(lst, bk);
    const uids = lst.map(c => c.uid);
    out.push({ uids, keeper: uids.find(u => keep.has(u)) || uids[0] });
  }
  return { stackOf, stackN, sets: out };
}

// ---------------------------------------------------------------- Lineup: your layout applied to the channels
function newLayout() {
  const groups = DEFAULT_GROUPS.map((n, i) => ({ id: newId(), name: TYPE_DEFAULT_NAMES[n] || n, color: PALETTE[i % PALETTE.length] }));
  return { groups, members: {}, collection: null, unsortedPlace: "start", typeGroups: Object.fromEntries(DEFAULT_GROUPS.map((n, i) => [n, groups[i].id])) };
}
const emptyLog = () => ({ new: [], gone: [], removed: [], back: [], saved: [], skipped: [], notes: [] });
const devOf = u => u.includes("|") ? u.slice(0, u.indexOf("|")) : u;
const removeFirst = (l, x) => { const i = l.indexOf(x); if (i >= 0) l.splice(i, 1); };

// Your groups (the layout) applied to the DVR's channels (a Snapshot). Everything that changes the layout by rule
// lives here: new and missing channels, event sources, filing, duplicates, sorting, and what gets saved where.
// lineup.ch includes missing channels (in the layout but not on the DVR). It changes `L` in place.
// opts.collections: the DVR's collection list, if already known (otherwise read when first needed).
class Lineup {
  constructor(snap, L = null, opts = {}) {
    this.snap = snap; this.io = snap.io;
    this.L = L && L.groups ? L : newLayout();
    if (!this.L.members) this.L.members = {};
    for (const c of Object.values(this.L.dynamicSources || {})) { // older layouts kept this on the source
      const g = this.L.groups.find(g => g.id === c.group);
      if (g && !g.saveTo) {
        g.saveTo = c.saveTo === "main" ? "main" : "own";
        if (c.collSlug) { g.collSlug = c.collSlug; g.collName = c.collName ?? null; }
      }
      for (const k of ["saveTo", "collSlug", "collName"]) delete c[k];
    }
    this.devices = snap.devices; this.prio = snap.prio; this.hiddenUids = snap.hiddenUids;
    seedLayoutRules(this.L);
    this.stackFound = (snap.stackFound || {}).value || null;
    this.ch = new Map(snap.ch);
    this.rules = new Rules(this.L, this.devices);
    this.rules.vague = this.vagueGroups();
    this.missing = new Map(); this.keyOverride = {}; this.collections = opts.collections || null;
    this.log = emptyLog(); this.notices = {};
    this.offlineKept = 0; this.removed = []; this.removedNames = []; this.justArrived = [];
  }
  addMissing(uid, k, reason) {
    const dev = uid.slice(0, uid.indexOf("|")), d = this.devices.find(d => d.DeviceID === dev), rest = uid.slice(uid.indexOf("|") + 1);
    const c = { uid, key: jstr(k.key !== null && k.key !== undefined ? k.key : rest), altKeys: [], number: jstr(k.number), name: k.name || rest,
      callsign: "", logo: k.logo || "", hidden: false, categories: [], source: d ? (d.FriendlyName || dev) : (k.source || dev),
      deviceId: dev, hdhr: !!k.hdhr, raw: {}, m3uGroup: "", m3uGenres: "", missing: true, reason, favorite: false, hd: false };
    this.ch.set(uid, c); this.missing.set(uid, c);
  }
  // New channels → Unsorted (flagged), vanished ones stay in place marked missing (ended event-source channels
  // are forgotten), the snapshot of known channels is updated.
  reconcile() {
    const L = this.L, sn = this.snap, firstRun = !Array.isArray(L.known), known = new Set(L.known || []), info = L.knownInfo || {}, offline = sn.offline;
    this.offlineKept = 0; this.removed = [];
    if (!L.droppedKeys) L.droppedKeys = [];
    const dropped = L.droppedKeys;
    for (const u of L.known || []) {
      if (this.ch.has(u) || this.hiddenUids.has(u)) continue;
      const dev = devOf(u), ki = info[u] || {};
      if (this.dynCfg(dev) && !(dev in offline)) { // ended event: forget it, ignore its key if still in a collection
        if (ki.key !== null && ki.key !== undefined && !dropped.includes(jstr(ki.key))) dropped.push(jstr(ki.key));
        this.log.gone.push({ uid: u, name: "name" in ki ? ki.name : u, source: ki.source ?? "" });
        continue;
      }
      const wasMissing = !!ki.missing;
      this.addMissing(u, info[u] || {}, dev in offline ? "source didn't load" : (ki.reason || "no longer on the DVR"));
      if (dev in offline) this.offlineKept++;
      else if (!wasMissing) this.removed.push(u);
    }
    L.pendingNew = (L.pendingNew || []).filter(u => this.ch.has(u) && !this.dynCfg(u.split("|")[0]));
    const seen = new Set(), allG = [UNSORTED, EXCLUDED, ...L.groups.map(g => g.id)];
    for (const gid of Object.keys(L.members)) if (!allG.includes(gid)) delete L.members[gid];
    for (const gid of allG) {
      const out = [];
      for (const u of L.members[gid] || []) if (this.ch.has(u) && !seen.has(u)) { seen.add(u); out.push(u); }
      L.members[gid] = out;
    }
    this.justArrived = [];
    for (const [u, c] of this.ch) if (!seen.has(u)) {
      L.members[UNSORTED].push(u);
      if (!firstRun && !known.has(u)) {
        const dyn = this.dynCfg(c.deviceId);
        if (!dyn) this.justArrived.push(u);
        else if (this.log) { // a new live event: counted in the update summary ("events: N added")
          const g = (L.groups || []).find(x => x.id === dyn.group);
          this.log.new.push({ uid: u, name: c.name, source: c.source, group: g ? g.name : "", why: "event source" });
        }
      }
    }
    // A copy set aside as a duplicate comes back when the copy it was set aside for is gone (removed, hidden, its
    // source disabled): it's filed like a new arrival and flagged for review. Not while that source just didn't load.
    const setAside = L.dupMoved || {};
    for (const [u, k] of Object.entries(setAside)) {
      const kc = this.ch.get(k);
      if ((kc && !kc.missing) || devOf(k) in offline) continue;
      delete setAside[u];
      const c = this.ch.get(u);
      if (!c || c.missing || !(L.members[EXCLUDED] || []).includes(u)) continue;
      removeFirst(L.members[EXCLUDED], u); L.members[UNSORTED].push(u);
      if (!this.dynCfg(c.deviceId)) this.justArrived.push(u);
      if (this.log) this.log.notes.push(`${c.name}: the copy it was set aside for is gone, so it's back in the lineup`);
    }
    const liveKeys = new Set([...this.ch.values()].filter(c => !c.missing).map(c => jstr(c.key)));
    L.droppedKeys = dropped.filter(k => !liveKeys.has(k)).slice(-1000);
    this.enforceDynamic();
    for (const u of this.justArrived) if (!L.pendingNew.includes(u)) L.pendingNew.push(u);
    this.removedNames = this.removed.map(u => (info[u] || {}).name || (L.knownNames || {})[u] || u.slice(u.indexOf("|") + 1));
    this.removed.forEach((u, i) => this.log.removed.push({ uid: u, name: this.removedNames[i], source: (info[u] || {}).source ?? "" }));
    if (this.log.back) for (const u of known) { // missing before, on the DVR again (a source re-enabled…)
      const c = this.ch.get(u);
      if (c && !c.missing && (info[u] || {}).missing) this.log.back.push({ uid: u, name: c.name, source: c.source });
    }
    this.snapshotKnown();
    delete L.knownNames;
    this.sortList(UNSORTED, "number");
  }
  snapshotKnown() {
    this.L.known = [...this.ch.keys()];
    const ki = {};
    for (const [u, c] of this.ch) ki[u] = { name: c.name, number: c.number, key: c.key, hdhr: c.hdhr, logo: c.logo, source: c.source, ...(c.missing ? { missing: true, reason: c.reason } : {}) };
    this.L.knownInfo = ki;
  }
  // Playlist group titles shared by every channel of a source (5 or more): a label like "HD", not a category
  vagueGroups() {
    const byDev = new Map();
    for (const c of this.ch.values()) if (!c.missing) { if (!byDev.has(c.deviceId)) byDev.set(c.deviceId, []); byDev.get(c.deviceId).push(c.m3uGroup || ""); }
    const out = new Set();
    for (const [d, gs] of byDev) if (gs.length >= 5 && gs[0] && gs.every(g => g === gs[0])) out.add(d + "\u0000" + gs[0]);
    return out;
  }
  // Each dynamic (event) source: its group exists, its channels are in it, sorted
  enforceDynamic() {
    const L = this.L;
    for (const [dev, cfg] of Object.entries(L.dynamicSources || {})) {
      let g = L.groups.find(g => g.id === cfg.group);
      if (!g) {
        const d = this.devices.find(d => d.DeviceID === dev);
        g = this.ensureGroup(cfg.groupName || (d ? d.FriendlyName || dev : dev));
        cfg.group = g.id;
      }
      cfg.groupName = g.name;
      const target = this.members(g.id), excl = new Set(this.members(EXCLUDED));
      const mine = [...this.ch].filter(([, c]) => c.deviceId === dev && !c.hidden).map(([u]) => u);
      const elsewhere = mine.filter(u => !target.includes(u) && !excl.has(u));
      if (elsewhere.length) this.move(elsewhere, g.id);
      this.sortList(g.id, cfg.sort || "number");
    }
  }
  async loadCollections(force = false) {
    if (this.collections === null || force) { const c = await this.io.json("/dvr/collections/channels"); this.collections = Array.isArray(c) ? c : []; }
    return this.collections;
  }
  mainCollection() {
    const L = this.L, colls = this.collections || [];
    let main = colls.find(c => c.slug === L.collection) || null;
    if (!main && L.collectionName) { const same = colls.filter(c => collName(c) === L.collectionName); main = same.length === 1 ? same[0] : null; }
    return main;
  }
  // Match the main collection's items back to channels, remembering the exact item string each one uses (so
  // saving keeps the DVR's identifiers). Items not on the DVR are kept, as missing channels.
  matchCollection() {
    const main = this.mainCollection(), byKey = new Map(), byAlt = new Map();
    // Entries kept from a collection (missing|key) belong to that collection: when another one is chosen, the ones
    // it doesn't have go away (they were never channels on your board)
    const inMain = new Set(((main || {}).items || []).map(jstr)), L = this.L;
    const stale = [...this.ch.keys()].filter(u => u.startsWith("missing|") && !inMain.has(u.slice(8)));
    if (stale.length) {
      const drop = new Set(stale);
      for (const u of stale) { this.ch.delete(u); this.missing.delete(u); }
      for (const g of Object.keys(L.members)) L.members[g] = L.members[g].filter(u => !drop.has(u));
      if (Array.isArray(L.known)) L.known = L.known.filter(u => !drop.has(u));
      for (const u of stale) { if (L.knownInfo) delete L.knownInfo[u]; if (L.missingAck) L.missingAck = L.missingAck.filter(x => x !== u); }
      L.pendingNew = (L.pendingNew || []).filter(u => !drop.has(u));
    }
    for (const [u, c] of this.ch) {
      if (!byKey.has(jstr(c.key))) byKey.set(jstr(c.key), u);
      for (const a of c.altKeys || []) if (!byAlt.has(a)) byAlt.set(a, u);
    }
    this.keyOverride = {}; const rank = {}; let added = false;
    const dropped = new Set(this.L.droppedKeys || []), hiddenKeys = this.snap.hiddenKeys;
    ((main || {}).items || []).forEach((k, i) => {
      k = jstr(k);
      let u = byKey.get(k) || byAlt.get(k);
      if (!u && (dropped.has(k) || hiddenKeys.has(k))) return; // an ended event (next save drops it) / hidden on the DVR
      if (!u) {
        u = `missing|${k}`;
        if (!this.ch.has(u)) { this.addMissing(u, { key: k, name: k, source: "unknown source" }, "in this collection but not on the DVR"); added = true; }
        byKey.set(k, u);
      }
      if (!(u in rank)) { rank[u] = i; this.keyOverride[u] = k; }
    });
    if (added) {
      const placed = new Set(Object.values(this.L.members).flat());
      for (const u of this.ch.keys()) if (u.startsWith("missing|") && !placed.has(u)) this.members(UNSORTED).push(u);
      this.snapshotKnown();
    }
    return rank;
  }
  // Separate collections: relink renamed ones, flag deleted ones (never recreated silently)
  reconcileManaged() {
    const colls = this.collections || [], flagged = [];
    for (const g of this.L.groups) {
      if (!g.collSlug || g.collState === "deleted") continue;
      const same = colls.find(c => c.slug === g.collSlug);
      if (same) { g.collName = collName(same); continue; }
      const byName = colls.filter(c => collName(c) === g.collName);
      if (byName.length === 1) { g.collSlug = byName[0].slug; continue; }
      g.collState = "deleted"; flagged.push(g.collName || g.name);
    }
    if (flagged.length) this.notices.deleted = flagged;
    return flagged;
  }
  // Bring back the missing channels the layout knows about, without changing anything (for page operations)
  attach() {
    const info = this.L.knownInfo || {};
    for (const u of this.L.known || []) if (!this.ch.has(u) && !this.hiddenUids.has(u) && u.includes("|")) this.addMissing(u, info[u] || {}, (info[u] || {}).reason || "no longer on the DVR");
    return this;
  }
  // What the page does on load, minus filing (which waits for guide data): see fileNew
  async open() { await this.loadCollections(); this.reconcile(); this.reconcileManaged(); this.matchCollection(); return this; }

  // --- where the rules put a channel
  guess(c, asIs = false) { return this.rules.guess(c, asIs); }
  // The group a rule's target is (null if it names a group that doesn't exist yet)
  targetGid(t) {
    if ("gid" in t) return this.L.groups.some(g => g.id === t.gid) ? t.gid : null;
    const want = t.name.toLowerCase();
    return (this.L.groups.find(g => g.name.toLowerCase() === want) || {}).id || null;
  }
  targetLabel(t) { const gid = this.targetGid(t); return gid ? this.groupLabel(gid) : `${t.name ?? "?"} (new group)`; }
  targetGroup(t) { const gid = this.targetGid(t); return gid ? this.L.groups.find(g => g.id === gid) : this.ensureGroup(t.name); }
  guessesJson(asIs = false) {
    const out = {};
    for (const [u, c] of this.snap.ch) { const r = this.guess(c, asIs); if (r) out[u] = { to: this.targetGid(r[0]), label: this.targetLabel(r[0]), why: r[1] }; }
    return out;
  }
  guideJson() {
    const out = {};
    for (const [u, c] of this.snap.ch) { const gt = this.rules.guideType(c); if (gt) out[u] = { type: this.groupLabel(gt.gid), share: gt.share }; }
    return out;
  }
  // File channels that just arrived (still in Unsorted) by the rules, then set lower-priority copies aside
  async fileNew(uids, auto = null) {
    const L = this.L;
    auto = auto === null ? L.autoNew !== false : auto;
    const uns = this.members(UNSORTED), arrived = uids.filter(u => uns.includes(u));
    for (const u of arrived) { const c = this.ch.get(u); this.log.new.push({ uid: u, name: c.name, source: c.source, group: "Unsorted", why: "" }); }
    let placed = 0;
    if (!auto || !arrived.length) return placed;
    const todo = arrived.filter(u => !this.srcOff(this.ch.get(u)) && !this.dynCfg(this.ch.get(u).deviceId));
    if (todo.length && !todo.every(u => this.ch.get(u).m3uGroup || this.ch.get(u).m3uGenres)) await this.snap.loadGuide(); // some have no playlist category: guide data helps
    for (const u of todo) {
      const c = this.ch.get(u), r = this.guess(c);
      if (!r) continue;
      const g = this.targetGroup(r[0]);
      this.insertByNumber(u, g.id);
      placed++;
      for (const x of this.log.new) if (x.uid === u) { x.group = g.name; x.why = r[1]; }
    }
    this.fileLowerCopies(arrived);
    return placed;
  }
  // Move into a group; if the group is in channel-number order, at its place in that order
  insertByNumber(uid, gid) {
    const l = this.members(gid);
    if (!this._nv) this._nv = new Map(); // channel numbers as numbers, worked out once per operation
    const num = x => { if (!this._nv.has(x)) this._nv.set(x, numVal(this.numberOf(x))); return this._nv.get(x); };
    const nums = l.map(num);
    let before = null;
    if (nums.every((v, i) => i === 0 || nums[i - 1] <= v)) { const mine = num(uid); const i = nums.findIndex(v => v > mine); before = i >= 0 ? l[i] : null; }
    this.move([uid], gid, before);
  }

  // --- editing rules
  // Replace one group's rules (from the Rules… editor)
  setGroupRules(gid, rules, settings = null) {
    const others = (this.L.rules || []).filter(r => r.group !== gid), mine = [];
    for (let r of rules || []) {
      r = Object.fromEntries(Object.entries(r).filter(([k]) => !k.startsWith("_") && k !== "newerDefault"));
      if (!RULE_KINDS.includes(r.kind)) continue;
      r.group = gid;
      const id = newId(); // (an id is drawn for every rule, as before, so ids come out the same)
      if (!("id" in r)) r.id = id;
      const s = SEED_BY_KEY[r.default || ""];
      if (s) r.edited = JSON.stringify([r.mode ?? null, [...(r.terms || [])], "antenna" in r ? r.antenna : true, "outright" in r ? r.outright : false])
        !== JSON.stringify([s.mode, s.terms, "antenna" in s ? s.antenna : true, "outright" in s ? s.outright : false]);
      mine.push(r);
    }
    this.L.rules = [...others, ...mine];
    for (const k of ["antennaGroup", "playlistGroups"]) if (settings && k in settings) this.L[k] = settings[k];
    seedLayoutRules(this.L);
    this.rules = new Rules(this.L, this.devices);
    this.rules.vague = this.vagueGroups();
  }
  // Channels whose destination changed because the rules changed, as suggestions (same shape as propose)
  ruleMoves(old) {
    this.markDups();
    const key = r => r ? JSON.stringify(r[0], Object.keys(r[0]).sort()) : null, out = [];
    for (const gid of [UNSORTED, ...this.L.groups.map(g => g.id)]) for (const u of [...(this.L.members[gid] || [])]) {
      const c = this.snap.ch.get(u);
      if (!c || this.dynCfg(c.deviceId) || this.srcOff(c) || c.stackOf) continue;
      const lst = this.dupSet.get(u);
      if (lst && this.keeperOf(lst) !== c) continue; // a lower copy of a duplicate stays where it is
      const before = old.guess(c), now = this.rules.guess(c);
      if (!now || key(before) === key(now)) continue;
      const to = this.targetGid(now[0]);
      if (to === gid) continue;
      out.push({ uid: u, from: gid, key: to || "new:" + now[0].name, to: this.targetLabel(now[0]), why: now[1], do: { target: now[0] } });
    }
    return out;
  }
  ruleMatches(gid) { return [...this.snap.ch.values()].filter(c => { const r = this.guess(c); return r && this.targetGid(r[0]) === gid; }).map(c => c.name); }

  // --- duplicates: which copy stays
  // The copy of a duplicate that stays: the one you chose; else, if only one copy is in the lineup, that one (it
  // reflects what's actually there); else the best (lists are sorted best first). The page's keeperOf matches this.
  keeperOf(lst) {
    const keep = new Set(this.L.dupKeep || []), chosen = lst.find(c => keep.has(c.uid));
    if (chosen) return chosen;
    const inLineup = lst.filter(c => this.groupOf(c.uid) !== EXCLUDED);
    return inLineup.length === 1 ? inLineup[0] : lst[0];
  }
  locate(uid) { for (const [g, l] of Object.entries(this.L.members)) { const i = l.indexOf(uid); if (i >= 0) return [g, i]; } return [UNSORTED, -1]; }
  // Keep one copy in the lineup and move the others to Excluded; the keeper takes the best existing spot
  applyDupSet(lst, keeper) {
    if (!this.L.dupMoved) this.L.dupMoved = {};
    const movedMap = this.L.dupMoved, inLineup = c => this.locate(c.uid)[0] !== EXCLUDED, others = lst.filter(c => c !== keeper);
    if (!inLineup(keeper)) {
      const spot = others.find(inLineup);
      if (spot) {
        for (const l of Object.values(this.L.members)) removeFirst(l, keeper.uid);
        const [g, i] = this.locate(spot.uid);
        this.L.members[g].splice(i, 0, keeper.uid);
      }
    }
    delete movedMap[keeper.uid];
    const moved = others.filter(inLineup);
    if (moved.length) this.move(moved.map(c => c.uid), EXCLUDED);
    for (const c of others) if (this.locate(c.uid)[0] === EXCLUDED) movedMap[c.uid] = keeper.uid;
    return moved.length;
  }
  // Keep this copy of a duplicated channel (dup dialog → Keep this one)
  keepCopy(uid) {
    this.markDups();
    const lst = this.dupSet.get(uid);
    if (!lst) return 0;
    const inSet = new Set(lst.map(c => c.uid));
    this.L.dupKeep = [...(this.L.dupKeep || []).filter(u => !inSet.has(u)), uid];
    return this.applyDupSet(lst, this.ch.get(uid));
  }

  // --- proposals: the rules suggest, you confirm (layout.declined[uid] = the suggestion you unticked)
  groupLabel(gid) { return ({ [EXCLUDED]: "Excluded", [UNSORTED]: "Unsorted" })[gid] || (this.L.groups.find(g => g.id === gid) || { name: "?" }).name; }
  // Where the rules would put each of these channels, if that's somewhere else
  propose(uids, asIs = false) {
    this.markDups();
    const out = [];
    for (const u of uids) {
      const c = this.ch.get(u);
      if (!c || c.missing || this.dynCfg(c.deviceId) || this.srcOff(c) || c.stackOf) continue;
      const frm = this.groupOf(u), lst = this.dupSet.get(u);
      if (lst) {
        const k = this.keeperOf(lst);
        if (k !== c && frm !== EXCLUDED) { out.push({ uid: u, from: frm, key: EXCLUDED, to: "Excluded", why: `duplicate of ${k.source}'s copy (higher priority)`, do: { exclude: k.uid } }); continue; }
        if (k !== c) continue;
      }
      const r = this.guess(c, asIs);
      if (!r) continue;
      const gid = this.targetGid(r[0]);
      if (gid === frm) continue;
      out.push({ uid: u, from: frm, key: gid || "new:" + r[0].name, to: this.targetLabel(r[0]), why: r[1], do: { target: r[0] } });
    }
    return out;
  }
  // Resolve duplicates: keep the copy from the highest-priority source, exclude the others
  proposeDups() {
    this.markDups();
    const out = [], seen = new Set();
    for (const lst of this.dupSet.values()) {
      if (seen.has(lst)) continue;
      seen.add(lst);
      const k = this.keeperOf(lst);
      for (const c of lst) if (c !== k && this.groupOf(c.uid) !== EXCLUDED) {
        const why = `keep ${k.source}'s copy (${k.number}) instead` + (this.groupOf(k.uid) === EXCLUDED ? ", which takes this one's place" : "");
        out.push({ uid: c.uid, from: this.groupOf(c.uid), key: EXCLUDED, to: "Excluded", why, do: { dupset: lst.map(x => x.uid), keeper: k.uid } });
      }
    }
    return out;
  }
  // Apply the suggestions left ticked; remember the unticked ones so they come back unticked
  apply(ticked, unticked) {
    if (!this.L.declined) this.L.declined = {};
    const dec = this.L.declined;
    for (const it of ticked) {
      const u = it.uid, d = it.do || {};
      if (!this.ch.has(u)) continue;
      if ("target" in d) this.insertByNumber(u, this.targetGroup(d.target).id);
      else if ("exclude" in d) { this.move([u], EXCLUDED); if (!this.L.dupMoved) this.L.dupMoved = {}; this.L.dupMoved[u] = d.exclude; }
      else if ("dupset" in d) {
        const lst = d.dupset.filter(x => this.ch.has(x)).map(x => this.ch.get(x)), k = this.ch.get(d.keeper);
        if (k && lst.length) { this.applyDupSet(lst, k); this.L.dupKeep = [...(this.L.dupKeep || []).filter(x => !d.dupset.includes(x)), k.uid]; }
      }
      delete dec[u];
    }
    for (const it of unticked) dec[it.uid] = it.key;
    return ticked.length;
  }
  // “File these for me”: run the rules on just these channels (an explicit action, so no preview)
  fileSelected(uids) {
    const moved = [], none = [];
    for (const u of uids) {
      const c = this.ch.get(u);
      if (!c || c.missing || this.dynCfg(c.deviceId)) continue;
      const r = this.guess(c);
      if (!r) { none.push(c.name); continue; }
      const g = this.targetGroup(r[0]);
      if (this.groupOf(u) === g.id) continue;
      this.insertByNumber(u, g.id);
      moved.push(`${c.name} → ${g.name}`);
    }
    this.fileLowerCopies(uids);
    return [moved, none];
  }

  // --- saving
  // The collection items for these groups, in order: each channel once (by the string the collection already uses
  // for it), sources you excluded left out. Also the uids per group (for Preview).
  itemsOf(gids) {
    const items = [], used = new Set(), sections = [], excl = new Set(this.L.excludedSources || []);
    for (const gid of gids) {
      const rows = [];
      for (const uid of this.L.members[gid] || []) {
        if (excl.has(uid.split("|")[0])) continue;
        const key = this.keyOverride[uid] || this.keyOf(uid)[0];
        if (used.has(key)) continue;
        used.add(key); items.push(key); rows.push(uid);
      }
      sections.push({ gid, uids: rows });
    }
    return [items, sections];
  }
  // What a save writes: the main collection, then each group saved separately.
  // [{main, gid, slug, name, items, create, adopt, current, edited}] plus the main collection's sections.
  plan() {
    const L = this.L, colls = this.collections || [], main = this.mainCollection();
    this.matchCollection();
    // Unsorted (channels not filed yet) is saved like any group, wherever you put it (unsortedPlace); the end if
    // you haven't moved it. To leave channels out, they go to Excluded.
    const order = L.groups.map(g => g.id);
    order.splice(unsortedIndex(L), 0, UNSORTED);
    const own = new Set(L.groups.filter(g => (g.saveTo || "main") === "own").map(g => g.id));
    const gids = order.filter(id => !own.has(id));
    const [items, sections] = this.itemsOf(gids);
    const plan = [{ main: true, gid: null, slug: (main || {}).slug ?? null, name: main ? collName(main) : "the main collection", items }];
    for (const g of L.groups) {
      if ((g.saveTo || "main") === "main" || g.collState === "deleted") continue;
      let coll = colls.find(c => c.slug === g.collSlug) || null, adopt = false;
      if (!coll) { // first save: reuse an existing collection with the group's name rather than making a second
        const same = colls.filter(c => collName(c) === (g.collName || g.name) && c.slug !== (main || {}).slug);
        if (same.length === 1) { coll = same[0]; adopt = true; }
      }
      if (coll && main && coll.slug === main.slug) continue; // same as the main collection: main wins
      plan.push({ main: false, gid: g.id, slug: (coll || {}).slug ?? null, name: coll ? collName(coll) : (g.collName || g.name), items: this.itemsOf([g.id])[0], create: !coll, adopt });
    }
    const last = L.lastSaved || {};
    for (const p of plan) {
      const cur = colls.find(c => c.slug === p.slug) || null;
      p.current = cur ? (cur.items || []).map(jstr) : null;
      p.edited = !!(cur && p.slug in last && JSON.stringify(p.current) !== JSON.stringify(last[p.slug]));
    }
    return [plan, sections];
  }
  // Write one plan entry to the DVR: create or adopt the collection if needed, replace only its items.
  // (Whoever forwards the PUT to the DVR keeps a copy of what it replaces: see the server.)
  async write(p) {
    let slug = p.slug;
    const g = this.L.groups.find(g => g.id === p.gid) || null;
    if (p.create) {
      slug = ((await this.io.send("POST", "/dvr/collections/channels/new", { name: p.name })) || {}).slug;
      if (!slug) throw new Error(`the DVR didn't return the new collection “${p.name}”`);
    }
    if (g && (p.create || p.adopt)) { g.collSlug = slug; g.collName = p.name; delete g.collState; }
    let fresh;
    try { fresh = (await this.io.json(`/dvr/collections/channels/${quote(slug)}`)) || {}; }
    catch { fresh = (this.collections || []).find(c => c.slug === slug) || {}; }
    await this.io.send("PUT", `/dvr/collections/channels/${quote(slug)}`, { ...fresh, items: p.items });
    if (!this.L.lastSaved) this.L.lastSaved = {};
    this.L.lastSaved[slug] = p.items.map(jstr);
    if (this.io.log) this.io.log(`Saved collection “${p.name}”: ${p.items.length} channels${p.create ? " (created)" : ""}`);
    return slug;
  }
  // Save: every collection in the plan → {done, error}
  // skip: plan keys ("main", or a group id) not to write this time; the layout stays unsaved if any are skipped
  async save(skip = []) {
    await this.loadCollections(true);
    const [all] = this.plan(), done = [], skipped = all.filter(p => skip.includes(planKey(p))).map(p => p.name);
    const plan = all.filter(p => !skip.includes(planKey(p)));
    let error = null;
    if (!all[0].slug && plan.includes(all[0])) error = "Pick or create a collection first";
    else for (const p of plan) {
      try { await this.write(p); done.push({ name: p.name, items: p.items.length, created: !!p.create }); }
      catch (e) { error = `${p.name}: ${errText(e)}`; break; }
    }
    if (!error && !skipped.length) this.L.unsaved = false;
    await this.loadCollections(true).catch(() => {});
    return { done, error, skipped, collections: this.collections };
  }
  pageJson() {
    return { layout: this.L, missing: [...this.missing.values()], keyOverride: this.keyOverride,
      guesses: this.guessesJson(), guessesAsIs: this.guessesJson(true), guideTypes: this.guideJson() };
  }

  // --- helpers over the layout
  members(gid) { if (!this.L.members[gid]) this.L.members[gid] = []; return this.L.members[gid]; }
  groupOf(uid) { for (const [g, l] of Object.entries(this.L.members)) if (l.includes(uid)) return g; return UNSORTED; }
  dynCfg(dev) { return (this.L.dynamicSources || {})[dev] || null; }
  srcOff(c) { return (this.L.excludedSources || []).includes(c.deviceId); }
  numberOf(uid) { const c = this.ch.get(uid); return c ? c.number : ((this.L.knownInfo || {})[uid] || {}).number ?? ""; }
  keyOf(uid) {
    const c = this.ch.get(uid);
    if (c) return [c.key, c.altKeys];
    const k = ((this.L.knownInfo || {})[uid] || {}).key;
    return [jstr(k !== null && k !== undefined ? k : uid.slice(uid.indexOf("|") + 1)), []];
  }
  ensureGroup(typ) {
    const L = this.L;
    if (!L.typeGroups) L.typeGroups = {};
    const tg = L.typeGroups, want = TYPE_DEFAULT_NAMES[typ] || typ;
    let g = L.groups.find(g => tg[typ] && g.id === tg[typ]);
    if (!g) g = L.groups.find(g => [typ.toLowerCase(), want.toLowerCase()].includes(g.name.toLowerCase()));
    if (!g) { g = { id: newId(), name: want, color: PALETTE[L.groups.length % PALETTE.length] }; L.groups.push(g); L.members[g.id] = []; }
    tg[typ] = g.id;
    return g;
  }
  followers(uid) { return [...this.ch].filter(([, c]) => c.stackOf === uid).map(([u]) => u); }
  move(uids, to, before = null) {
    uids = uids.filter(u => this.ch.has(u));
    const seen = new Set(), out = [];
    for (const u of uids) for (const x of [u, ...this.followers(u)]) if (!seen.has(x)) { seen.add(x); out.push(x); }
    uids = out.filter(u => { const cfg = this.dynCfg(this.ch.get(u).deviceId); return !(cfg && cfg.group !== to && to !== EXCLUDED); });
    const moving = new Set(uids);
    if (before && moving.has(before)) {
      const d = this.members(to);
      let i = d.indexOf(before);
      while (i >= 0 && i < d.length && moving.has(d[i])) i++;
      before = i >= 0 && i < d.length ? d[i] : null;
    }
    for (const [g, l] of Object.entries(this.L.members)) if (l.some(u => moving.has(u))) this.L.members[g] = l.filter(u => !moving.has(u)); // one pass per list
    const dest = this.members(to), at = before && dest.includes(before) ? dest.indexOf(before) : dest.length;
    dest.splice(at, 0, ...uids);
  }
  sortList(gid, by) {
    const l = this.L.members[gid];
    if (!l || !l.length) return;
    const pos = new Map(l.map((u, i) => [u, i])), info = this.L.knownInfo || {};
    const c = u => this.ch.get(u) || { name: (info[u] || {}).name ?? u, number: (info[u] || {}).number ?? "", source: (info[u] || {}).source ?? "", callsign: "", favorite: false, hd: false };
    const ordv = u => { const m = NUM_RE.exec(jstr((this.L.ord || {})[u])); return m ? parseFloat(m[1]) : 1e12 + pos.get(u); }; // "My numbers"; unnumbered last
    const keys = {
      number: u => [numVal(c(u).number), nat(c(u).name), pos.get(u)],
      name: u => [nat(c(u).name), numVal(c(u).number), pos.get(u)],
      source: u => [c(u).source.toLowerCase(), numVal(c(u).number), pos.get(u)],
      callsign: u => [(c(u).callsign || c(u).name).toLowerCase(), numVal(c(u).number), pos.get(u)],
      favorite: u => [truthy(c(u).favorite) ? 0 : 1, pos.get(u)],
      hd: u => [truthy(c(u).hd) ? 0 : 1, pos.get(u)],
      mine: u => [ordv(u), pos.get(u)],
    };
    if (by === "reverse") l.reverse();
    else if (by === "name-desc") { sortBy(l, u => [numVal(c(u).number), pos.get(u)]); sortBy(l, u => nat(c(u).name), true); }
    else if (keys[by]) sortBy(l, keys[by]);
  }

  // --- duplicates and stacks
  markDups() {
    const r = analyzeDups(this.snap.ch, this.prio, this.L, this.stackFound);
    for (const c of this.ch.values()) c.stackOf = r.stackOf[c.uid] ?? null;
    this.dupSet = new Map();
    for (const st of r.sets) { const lst = st.uids.map(x => this.ch.get(x)); for (const u of st.uids) this.dupSet.set(u, lst); }
  }
  fileLowerCopies(uids) {
    this.markDups();
    const keep = new Set(this.L.dupKeep || []);
    if (!this.L.dupMoved) this.L.dupMoved = {};
    const moved = this.L.dupMoved;
    let n = 0;
    for (const u of uids) {
      const lst = this.dupSet.get(u);
      if (!lst) continue;
      const k = lst.find(c => keep.has(c.uid)) || lst[0];
      if (k.uid === u || this.groupOf(u) === EXCLUDED) continue;
      this.move([u], EXCLUDED);
      moved[u] = k.uid;
      n++;
      this.log.new = this.log.new.map(x => x.uid === u ? { ...x, group: "Excluded", why: `duplicate of ${k.source}'s copy` } : x);
    }
    return n;
  }

  // --- the scheduled update's save: the same plan as Save in the app, written only where that's safe
  async saveCollections() {
    const L = this.L;
    if (L.autoSave === false) { this.log.skipped.push("saving after updates is off (Settings), so nothing was saved to the DVR"); return; }
    if (L.unsaved) { this.log.skipped.push("you have unsaved changes in the app, so nothing was saved to the DVR (Save there when you're ready)"); return; }
    if (!this.mainCollection()) this.log.skipped.push(!L.collection ? "no collection is chosen in the app yet" : "the collection you save to isn't on the DVR any more; open the app to pick one");
    const [plan] = this.plan(), last = L.lastSaved || {};
    for (const p of plan) {
      if (p.main && !p.slug) continue;
      if (p.create || p.adopt) { this.log.skipped.push(`“${p.name}” has no collection on the DVR yet (Save once in the app)`); continue; }
      if (!(p.slug in last)) { this.log.skipped.push(`“${p.name}” hasn't been saved from the app yet`); continue; }
      if (p.edited) { this.log.skipped.push(`“${p.name}” was changed in Channels since the app last saved it, so it wasn't overwritten`); continue; }
      if (JSON.stringify(p.items) === JSON.stringify(p.current)) continue;
      const cur = p.current || [];
      await this.write(p);
      const a = new Set(p.items), b = new Set(cur);
      this.log.saved.push({ name: p.name, items: p.items.length, added: [...a].filter(x => !b.has(x)).length, removed: [...b].filter(x => !a.has(x)).length });
    }
  }
}
const planKey = p => p.main ? "main" : p.gid;
// Where Unsorted sits among the groups: unsortedPlace is "start", or the id of the group it follows; anything else
// (not set, or that group is gone) means the end. (An older setting, unsortedFirst, meant the start.)
function unsortedIndex(L) {
  const at = L.unsortedPlace ?? (L.unsortedFirst ? "start" : null);
  if (at === "start") return 0;
  const i = L.groups.findIndex(g => g.id === at);
  return i >= 0 ? i + 1 : L.groups.length;
}
function summarize(lg) {
  const parts = [], lin = lg.new.filter(x => x.why !== "event source"), ev = lg.new.filter(x => x.why === "event source");
  if (lin.length) parts.push(`${lin.length} new channel${lin.length !== 1 ? "s" : ""}`);
  if ((lg.removed || []).length) parts.push(`${lg.removed.length} no longer on the DVR (marked missing)`);
  if ((lg.back || []).length) parts.push(`${lg.back.length} back on the DVR`);
  if (ev.length || lg.gone.length) parts.push(`events: ${ev.length} added, ${lg.gone.length} ended`);
  if (lg.saved.length) parts.push("saved " + lg.saved.map(s => `“${s.name}”`).join(", "));
  if (lg.skipped.length) parts.push(`${lg.skipped.length} not saved`);
  return parts.length ? parts.join("; ") : "No changes";
}
// One scheduled (or Update Now) run: the page's load path (reconcile, filing new channels), then save.
// hooks.revNow(): the layout's current revision (to check nothing changed it meanwhile); hooks.commit(L): write it.
// → the run's record ({status, summary, new, gone, removed, saved, skipped, notes})
async function runUpdate(io, L0, hooks) {
  const log = emptyLog(), result = (status, summary) => ({ status, summary, ...log });
  if (!L0 || !L0.groups || !Array.isArray(L0.known)) return result("skipped", "Open the app once first, so it can take a snapshot of your channels.");
  const rev0 = L0.rev || 0, before = JSON.stringify(L0);
  const sn = await new Snapshot(io).load(L0);
  const excluded = new Set(L0.excludedSources || []);
  const offline = Object.entries(sn.offline).filter(([d]) => !excluded.has(d)).map(([, n]) => n);
  if (offline.length) return result("skipped", `Couldn't load channels from ${offline.join(", ")}; will try again next time.`);
  const lu = new Lineup(sn, L0);
  lu.log = log;
  await lu.open();
  await lu.fileNew(lu.justArrived);
  for (const g of lu.notices.deleted || []) log.skipped.push(`“${g}” was deleted in Channels, so it isn't saved any more (the app flags the group)`);
  return hooks.locked(async () => {
    if ((await hooks.revNow()) !== rev0) return result("skipped", "Your layout changed while updating; will try again next time.");
    await lu.saveCollections();
    if (JSON.stringify(lu.L) !== before) { lu.L.lastAuto = new Date().toISOString().replace(/\.\d+Z$/, "Z"); await hooks.commit(lu.L); }
    return result("ok", summarize(log));
  });
}
// 'off' / '0' → 0; '90' or '90m' → 90; '6h' → 360; '1d' → 1440. Minutes.
function parseEvery(v) {
  v = String(v ?? "").trim().toLowerCase();
  if (["", "off", "no", "false", "never", "0"].includes(v)) return 0;
  const m = /^(\d+(?:\.\d+)?)\s*(m|min|mins|minutes?|h|hr|hrs|hours?|d|days?)?$/.exec(v);
  if (!m) throw new Error(`can't read update interval '${v}' (try 30m, 1h, 6h, off)`);
  const n = parseFloat(m[1]) * ({ h: 60, d: 1440 }[(m[2] || "m")[0]] || 1);
  return n ? Math.max(5, Math.trunc(n)) : 0;
}

// Everything a page operation needs, the way the page asks for it: op name, body → result (with pageJson()).
// L is changed in place; snap is the page's snapshot; collections the DVR's list (null: read it).
async function layoutOp(snap, L, op, body = {}, collections = null) {
  let lu = new Lineup(snap, L, { collections }), extra = {};
  if (op === "reset") { // default groups, everything back in Unsorted; keeps the collection and the snapshot
    const old = { ...lu.L }, keep = ["collection", "collectionName", "known", "knownInfo", "rev"];
    for (const k of Object.keys(lu.L)) delete lu.L[k];
    Object.assign(lu.L, newLayout(), Object.fromEntries(keep.filter(k => k in old).map(k => [k, old[k]])));
    lu = new Lineup(snap, lu.L, { collections });
  }
  if (op === "open" || op === "reset") {
    await lu.open();
    extra = { arrived: lu.justArrived, removed: lu.removed, removedNames: lu.removedNames, offlineKept: lu.offlineKept, deleted: lu.notices.deleted || [] };
  } else { lu.attach(); await lu.loadCollections(); lu.matchCollection(); }
  if (op === "file-new") extra = { placed: await lu.fileNew(body.uids || []) };
  else if (op === "match") { await lu.loadCollections(true); extra = { deleted: lu.reconcileManaged() }; lu.matchCollection(); }
  else if (op === "propose") extra = { items: body.dups ? lu.proposeDups() : lu.propose(body.uids || [], !!body.asIs) };
  else if (op === "apply") extra = { moved: lu.apply(body.ticked || [], body.unticked || []) };
  else if (op === "keep") extra = { moved: lu.keepCopy(body.uid) };
  else if (op === "file-selected") { const [moved, none] = lu.fileSelected(body.uids || []); extra = { moved, none }; }
  else if (op === "sort") for (const gid of body.gids || []) lu.sortList(gid, body.by || "number");
  else if (op === "rules" || op === "rules-preview") {
    const old = lu.rules;
    lu.setGroupRules(body.gid, body.rules || [], body.settings);
    const matches = lu.ruleMatches(body.gid);
    extra = { items: lu.ruleMoves(old), matches: matches.length, sample: matches.slice(0, 8) };
  }
  else if (op === "rule-defaults") extra = { rules: defaultRulesFor(body.gid, lu.L) };
  else if (op === "plan") { await lu.loadCollections(true); const [plan, sections] = lu.plan(); extra = { plan, sections }; }
  else if (op === "save") extra = await lu.save(body.skip || []);
  return { ...lu.pageJson(), ...extra, lineup: lu };
}

return {
  UNSORTED, EXCLUDED, PALETTE, DEFAULT_GROUPS, TYPE_DEFAULT_NAMES, RULE_KINDS, GUIDE_HOURS, chanName, SEED_RULES, SEED_BY_KEY, GENERIC_PLAYLIST, GUIDE_SKIP,
  jstr, numVal, nat, pyRound, pyDumps, sha1, seedHash, sortBy, newId, isHdhr, isM3u, normName, firstGroup, collName, quote,
  termFrag, compileTerms, badTerm, patternTerms, condText, condMatches, textMatcher, TEXT_HOW, TEXT_HOW_NOT, TEXT_FIELDS, COND_FIELDS, Rules, seedLayoutRules, defaultRulesFor,
  parseM3u, m3uForDevice, profilesFromXmltv, profilesFromJson, guideProfiles, guideSummary, guideCache,
  Snapshot, analyzeDups, guideAgree, gnId, unsortedIndex, betterKey, stationTable, CALL_SIGN, newLayout, Lineup, summarize, runUpdate, parseEvery, layoutOp, setIdGen,
};
});
