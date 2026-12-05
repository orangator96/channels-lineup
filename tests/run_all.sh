#!/usr/bin/env bash
# Runs every test against the mock DVR. Needs: python3 -m pip install playwright && python3 -m playwright install chromium
# Usage: tests/run_all.sh            (exit code = number of failing tests)
# Each result goes to $TEST_REPORT (default /tmp/test_report.tsv): status, test, checks, what it covers.
# "checks" counts the test's own assertions (PASS lines, or node:test passes); 0 means it only fails on a crash,
# a script error in the page, or an error it prints. tests/report.py turns the file into a summary.
cd "$(dirname "$0")/.." || exit 1
source tests/common.sh
REPORT=${TEST_REPORT:-/tmp/test_report.tsv}; : > "$REPORT"
fail=0; results=()
# what a test covers: its opening comment, all its lines, without "(mock DVR)"
about() { awk '/^(#|\/\/)/ { sub(/^(#|\/\/) ?/, ""); printf "%s%s", (n++ ? " " : ""), $0; next } { exit }' "$1" | sed -E 's/ ?\(mock DVR\)\.?//'; }
record() {  # record <ok|FAIL> <name> <checks> <description>
  printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" >> "$REPORT"
  if [ "$1" = ok ]; then results+=("ok   $2"); else fail=$((fail+1)); results+=("FAIL $2"); fi
}
# a browser test's output → ok or FAIL, and its checks
judge() {  # judge <name> <description> <output> [strict]: strict also needs "errors: []" or a PASS line
  local n; n=$(echo "$3" | grep -cE "^PASS")
  if echo "$3" | grep -qE "^FAIL|Traceback" || { [ -n "$4" ] && ! echo "$3" | grep -qE "^errors: \[\]$|^PASS"; }; then
    record FAIL "$1" "$n" "$2"; echo "$3" | tail -15
  elif echo "$3" | grep -qE "^errors: \[.+\]$"; then
    record FAIL "$1" "$n" "$2 (script errors in the page)"; echo "$3" | grep "^errors"
  else record ok "$1" "$n" "$2"; fi
}
# engine unit tests first: fast, no browser
if node --test tests/*.test.js >/tmp/unit.log 2>&1; then st=ok; else st=FAIL; grep -E "not ok|Error" /tmp/unit.log | head -8; fi
record "$st" "tests/engine.test.js" "$(grep -oE '^# pass [0-9]+' /tmp/unit.log | grep -oE '[0-9]+')" "Engine and DVR helpers: rules and matching, duplicates, updates, playlists, the event stream, odd input"
run() {  # run <test file> [env for the mock DVR]
  echo "$(date +%T) $1" >&2
  start "$2"
  judge "$1" "$(about "$1")" "$(timeout 300 python3 "$1" 2>&1)" strict
}
for t in tests/ui/*.py; do case "$t" in *t10.py) run "$t" "MANY=1";; *) run "$t";; esac; done
for t in tests/e2e.py tests/rules_ui.py tests/help_ui.py tests/versions_ui.py tests/batch_ui.py tests/rename_ui.py tests/missing_coll_ui.py tests/edge_ui.py; do run "$t"; done
# a messy DVR event stream (garbage, split and multi-line messages, bare CRs, control characters): every real event is read
start "MOCK_EVENTS=odd"; sleep 10
n=$(grep -ac "DVR event (first of its kind): \(devices.updated:M3U-Split\|bare.cr:M3U-CR\|multi.line\|unicod\|channels.updated:M3U-Test\)" /tmp/s.log)
if [ "$n" = 5 ] && curl -sf -o /dev/null http://localhost:18090/; then record ok "odd DVR event stream" 5 "The server reads every real event from a messy stream: garbage, split and multi-line messages, bare CRs"
else record FAIL "odd DVR event stream" "$n" "The server reads every real event from a messy stream ($n of 5 read)"; grep -a "DVR event" /tmp/s.log | tail -8; fi
# dvr_ui starts the app pointed at nothing, then connects it from the page
start; stop_app; app "" 127.0.0.1:9
judge tests/dvr_ui.py "$(about tests/dvr_ui.py)" "$(timeout 300 python3 tests/dvr_ui.py 2>&1)"
# setup_ui starts the app with no DVR address at all
start; stop_app; app "-u CHANNELS_DVR"
judge tests/setup_ui.py "$(about tests/setup_ui.py)" "$(timeout 300 python3 tests/setup_ui.py 2>&1)"
# setup_flow: first run with the setup on
start; stop_app; NO_SETUP= app "" 127.0.0.1:18089
judge tests/setup_flow.py "$(about tests/setup_flow.py)" "$(timeout 300 python3 tests/setup_flow.py 2>&1)"
pkill -f mock_dvr.py; stop_app
printf '%s\n' "${results[@]}"; echo "$fail failing"
exit $fail
