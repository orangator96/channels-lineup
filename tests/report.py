#!/usr/bin/env python3
"""Turns tests/run_all.sh's results ($TEST_REPORT, default /tmp/test_report.tsv) into a report.

  tests/report.py              Markdown summary (CI appends it to the run's summary page)
  tests/report.py --outputs    suites=… passed=… failed=… checks=… walkthroughs=… lines (CI step outputs)
  tests/report.py --line       one line for release notes
"""
import os
import sys

path = os.environ.get("TEST_REPORT", "/tmp/test_report.tsv")
rows = []
if os.path.exists(path):
    for line in open(path, encoding="utf-8"):
        parts = line.rstrip("\n").split("\t")
        if len(parts) == 4:
            status, name, checks, about = parts
            rows.append({"ok": status == "ok", "name": name, "checks": int(checks) if checks.isdigit() else 0, "about": about})

suites, passed = len(rows), sum(r["ok"] for r in rows)
failed, checks = suites - passed, sum(r["checks"] for r in rows)
walkthroughs = sum(1 for r in rows if not r["checks"])

if "--outputs" in sys.argv:
    print(f"suites={suites}\npassed={passed}\nfailed={failed}\nchecks={checks}\nwalkthroughs={walkthroughs}")
elif "--line" in sys.argv:
    if not suites:
        print("Tests: no results.")
    else:
        verdict = f"all {suites} test suites passed" if not failed else f"{failed} of {suites} test suites failed"
        print(f"Tests: {verdict} ({checks} checks, against a mock Channels DVR).")
else:
    head = "✅ All tests passed" if suites and not failed else ("❌ Some tests failed" if suites else "⚠️ No test results")
    print(f"## {head}\n")
    print(f"**{passed} of {suites}** test suites passed · **{checks}** checks · run against a mock Channels DVR, "
          "with a real browser for the page.\n")
    print("| | What it covers | Checks | Test |\n|---|---|---|---|")
    for r in sorted(rows, key=lambda r: (r["ok"], r["name"])):
        mark = "✅" if r["ok"] else "❌"
        n = str(r["checks"]) if r["checks"] else "walk-through"
        about = r["about"].replace("|", "\\|")
        print(f"| {mark} | {about} | {n} | `{r['name']}` |")
    print(f"\n*Checks* are the test's own assertions. A *walk-through* ({walkthroughs} here) drives the page through a "
          "task and fails on a crash, a script error in the page or an error it reports, but doesn't check the "
          "results itself.\n\nNot covered: a real Channels DVR, and Channels' own apps showing the collections.")
