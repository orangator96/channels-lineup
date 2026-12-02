#!/usr/bin/env python3
"""Builds channels_sorter.py from src/server_template.py + src/ui.html.
   python3 build.py          write channels_sorter.py
   python3 build.py --check  fail if channels_sorter.py is out of date (used by CI)"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
tpl = open(os.path.join(here, "src", "server_template.py")).read()
page = open(os.path.join(here, "src", "ui.html")).read()
assert '"""' not in page, 'ui.html must not contain """'
out = tpl.replace("__PAGE__", page)
dest = os.path.join(here, "channels_sorter.py")
if "--check" in sys.argv:
    if open(dest).read() != out:
        sys.exit("channels_sorter.py is stale: run python3 build.py and commit")
    print("channels_sorter.py is up to date")
else:
    open(dest, "w").write(out); os.chmod(dest, 0o755); print("wrote", dest)
