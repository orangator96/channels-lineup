#!/usr/bin/env python3
"""Builds channels_lineup.py from src/server_template.py + src/updater.py + src/rules.py + src/ui.html
   + docs/USER_GUIDE.md (the in-app help).
   python3 build.py          write channels_lineup.py
   python3 build.py --check  fail if channels_lineup.py is out of date (used by CI)"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
tpl = open(os.path.join(here, "src", "server_template.py")).read()
page = open(os.path.join(here, "src", "ui.html")).read()
assert '"""' not in page, 'ui.html must not contain """'
upd = open(os.path.join(here, "src", "updater.py")).read() + "\n\n" + open(os.path.join(here, "src", "rules.py")).read()
assert tpl.count("# __UPDATER__") == 1 and tpl.count("__PAGE__") == 1
guide = open(os.path.join(here, "docs", "USER_GUIDE.md")).read()
assert '"""' not in guide and not guide.endswith("\\"), 'USER_GUIDE.md must not contain """'
# every in-app help link must point at a heading of the guide (so renaming a section can't break the help)
import re
slug = lambda h: re.sub(r"[^a-z0-9 -]", "", h.strip().lower()).replace(" ", "-")
anchors = {slug(h) for h in re.findall(r"^#{1,4} (.+)$", guide, re.M)}
links = set(re.findall(r'(?:data-help="|helpLink\(")([a-z0-9-]+)"', page))
missing = sorted(links - anchors - {"top"})  # "top" = the start of the guide
if missing:
    sys.exit("Help links with no matching heading in docs/USER_GUIDE.md: " + ", ".join(missing))
assert tpl.count("__GUIDE__") == 1
out = tpl.replace("# __UPDATER__", upd.rstrip() + "\n").replace("__GUIDE__", guide).replace("__PAGE__", page)
dest = os.path.join(here, "channels_lineup.py")
if "--check" in sys.argv:
    if open(dest).read() != out:
        sys.exit("channels_lineup.py is stale: run python3 build.py and commit")
    print("channels_lineup.py is up to date")
else:
    open(dest, "w").write(out); os.chmod(dest, 0o755); print("wrote", dest)
