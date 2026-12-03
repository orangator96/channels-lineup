// The JS engine (src/engine.js) running tests/parity/ops.json against a DVR → JSON results on stdout.
// usage: node run_js.js DVR_URL [layout.json]
const fs = require("fs"), path = require("path");
const E = require("../../src/engine.js"), { dvrIo } = require("../../src/dvr_io.js");
let n = 0; E.setIdGen(() => "g" + String(++n).padStart(7, "0"));
(async () => {
  const dvr = process.argv[2], io = dvrIo(() => dvr);
  let L = process.argv[3] ? JSON.parse(fs.readFileSync(process.argv[3], "utf8")) : null;
  const ops = JSON.parse(fs.readFileSync(path.join(__dirname, "ops.json"), "utf8"));
  const snap = await new E.Snapshot(io).load(L);
  const out = []; let lastItems = [], lastOpen = {};
  const groupsOf = L => [E.UNSORTED, ...L.groups.map(g => g.id)];
  const copy = x => x === null ? null : JSON.parse(JSON.stringify(x));
  const strip = r => { const { lineup, ...rest } = r; return rest; };
  for (const o of ops) {
    let op = o.op, body = { ...(o.body || {}) };
    if (op === "snapshot") { out.push({ op, r: snap.toJSON() }); continue; }
    if (op === "guide") {
      const info = await snap.loadGuide(), lu = new E.Lineup(snap, copy(L));
      out.push({ op, r: { guide: info, guesses: lu.guessesJson(), guessesAsIs: lu.guessesJson(true), guideTypes: lu.guideJson(), derived: snap.derivedJson() } }); continue;
    }
    if (op === "analyze") { out.push({ op, r: E.analyzeDups(snap.ch, snap.prio, L, (snap.stackFound || {}).value || null) }); continue; }
    if (op === "forget-known") {
      const drop = L.known.slice(-o.n); L.known = L.known.slice(0, -o.n);
      for (const l of Object.values(L.members)) for (const u of drop) { const i = l.indexOf(u); if (i >= 0) l.splice(i, 1); }
      out.push({ op, r: drop }); continue;
    }
    if (o.uidsFrom) body.uids = o.uidsFrom === "all" ? groupsOf(L).flatMap(g => L.members[g] || []) : [...(L.members[o.uidsFrom] || [])];
    if (op === "apply-all") { op = "apply"; body = { ticked: lastItems, unticked: [] }; }
    if (op === "sort") body = { gids: groupsOf(L), by: o.by };
    if (op === "file-new") body = { uids: lastOpen.arrived || [] };
    if (op === "keep-second") { const a = E.analyzeDups(snap.ch, snap.prio, L, (snap.stackFound || {}).value || null); op = "keep"; body = { uid: a.sets.length ? a.sets[0].uids[a.sets[0].uids.length - 1] : null }; }
    if (["rules", "rules-preview", "rule-defaults"].includes(op)) {
      const gid = L.groups[1].id;
      let rules = L.rules.filter(r => r.group === gid);
      if (o.custom) rules = [...rules, { kind: "custom", when: "any", conds: [{ field: "name", value: "a" }, { field: "number", value: "1", value2: "20" }] },
        { kind: "names", mode: "word", terms: ["fox", "/w[a-z]+/"] }];
      body = { gid, rules: copy(rules), settings: { antennaGroup: null } };
    }
    const persist = !["propose", "rules-preview", "rule-defaults", "plan"].includes(op);
    const work = copy(L);
    const r = strip(await E.layoutOp(snap, work, op, body));
    if (op === "open" || op === "reset") lastOpen = r;
    if (op === "propose") lastItems = r.items;
    out.push({ op: o.op, r: JSON.parse(JSON.stringify(r)) });
    if (persist) L = r.layout;
  }
  process.stdout.write(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
