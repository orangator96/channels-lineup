#!/usr/bin/env python3
"""Builds channels_lineup.py from src/server_template.py + src/updater.py + src/rules.py + src/ui.html.
   python3 build.py          write channels_lineup.py
   python3 build.py --check  fail if channels_lineup.py is out of date (used by CI)"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
tpl = open(os.path.join(here, "src", "server_template.py")).read()
page = open(os.path.join(here, "src", "ui.html")).read()
assert '"""' not in page, 'ui.html must not contain """'
upd = open(os.path.join(here, "src", "updater.py")).read() + "\n\n" + open(os.path.join(here, "src", "rules.py")).read()
assert tpl.count("# __UPDATER__") == 1 and tpl.count("__PAGE__") == 1
out = tpl.replace("# __UPDATER__", upd.rstrip() + "\n").replace("__PAGE__", page)
dest = os.path.join(here, "channels_lineup.py")
if "--check" in sys.argv:
    if open(dest).read() != out:
        sys.exit("channels_lineup.py is stale: run python3 build.py and commit")
    print("channels_lineup.py is up to date")
else:
    open(dest, "w").write(out); os.chmod(dest, 0o755); print("wrote", dest)
