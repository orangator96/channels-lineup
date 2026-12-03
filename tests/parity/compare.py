# Compares the two engines' results op by op: python3 compare.py py.json js.json
import json, sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
IGNORE = {"lineup", "notes"}  # notes: error wording differs between Python and Node
def norm(x):
    if isinstance(x, dict): return {k: norm(v) for k, v in x.items() if k not in IGNORE}
    if isinstance(x, list): return [norm(v) for v in x]
    if isinstance(x, float) and x.is_integer(): return int(x)
    return x
def diff(p, q, path, out):
    if len(out) > 12: return
    if isinstance(p, dict) and isinstance(q, dict):
        for k in sorted(set(p) | set(q)):
            if k not in p: out.append(f"{path}.{k}: only in JS = {json.dumps(q[k])[:120]}")
            elif k not in q: out.append(f"{path}.{k}: only in Python = {json.dumps(p[k])[:120]}")
            else: diff(p[k], q[k], f"{path}.{k}", out)
    elif isinstance(p, list) and isinstance(q, list):
        if len(p) != len(q): out.append(f"{path}: {len(p)} items in Python, {len(q)} in JS")
        for i, (x, y) in enumerate(zip(p, q)): diff(x, y, f"{path}[{i}]", out)
    elif p != q: out.append(f"{path}: Python {json.dumps(p)[:100]} vs JS {json.dumps(q)[:100]}")
bad = 0
for i, (x, y) in enumerate(zip(a, b)):
    out = []; diff(norm(x["r"]), norm(y["r"]), "", out)
    print(("ok  " if not out else "DIFF") + f" {i:2} {x['op']}")
    for d in out[:12]: print("      " + d)
    bad += bool(out)
print(f"{len(a)} ops, {bad} with differences"); sys.exit(1 if bad or len(a) != len(b) else 0)
