#!/usr/bin/env bash
# Runs every test against the mock DVR. Needs: python3 -m pip install playwright && python3 -m playwright install chromium
# Usage: tests/run_all.sh            (exit code = number of failing tests)
cd "$(dirname "$0")/.." || exit 1
source tests/common.sh
fail=0; results=()
# engine unit tests first: fast, no browser
if node --test tests/*.test.js >/tmp/unit.log 2>&1; then results+=("ok   tests/engine.test.js"); else fail=$((fail+1)); results+=("FAIL tests/engine.test.js"); grep -E "not ok|Error" /tmp/unit.log | head -8; fi
run() {  # run <test file> [env for the mock DVR]
  echo "$(date +%T) $1" >&2
  start "$2"
  out=$(timeout 300 python3 "$1" 2>&1)
  if echo "$out" | grep -qE "^FAIL|Traceback" || ! echo "$out" | grep -qE "^errors: \[\]$|^PASS"; then
    fail=$((fail+1)); results+=("FAIL $1"); echo "$out" | tail -15
  elif echo "$out" | grep -qE "^errors: \[.+\]$"; then
    fail=$((fail+1)); results+=("FAIL $1 (page errors)"); echo "$out" | grep "^errors"
  else results+=("ok   $1"); fi
}
for t in tests/ui/*.py; do case "$t" in *t10.py) run "$t" "MANY=1";; *) run "$t";; esac; done
for t in tests/e2e.py tests/rules_ui.py tests/help_ui.py tests/versions_ui.py tests/batch_ui.py tests/rename_ui.py tests/missing_coll_ui.py tests/edge_ui.py; do run "$t"; done
# a messy DVR event stream (garbage, split and multi-line messages, bare CRs, control characters): every real event is read
start "MOCK_EVENTS=odd"; sleep 10
n=$(grep -ac "DVR event (first of its kind): \(devices.updated:M3U-Split\|bare.cr:M3U-CR\|multi.line\|unicod\|channels.updated:M3U-Test\)" /tmp/s.log)
if [ "$n" = 5 ] && curl -sf -o /dev/null http://localhost:18090/; then results+=("ok   odd DVR event stream"); else fail=$((fail+1)); results+=("FAIL odd DVR event stream ($n of 5 events read)"); grep -a "DVR event" /tmp/s.log | tail -8; fi
# dvr_ui starts the app pointed at nothing, then connects it from the page
start; stop_app; app "" 127.0.0.1:9
out=$(timeout 300 python3 tests/dvr_ui.py 2>&1)
if echo "$out" | grep -qE "^FAIL|Traceback"; then fail=$((fail+1)); results+=("FAIL tests/dvr_ui.py"); echo "$out" | tail -8; else results+=("ok   tests/dvr_ui.py"); fi
# setup_ui starts the app with no DVR address at all
start; stop_app; app "-u CHANNELS_DVR"
out=$(timeout 300 python3 tests/setup_ui.py 2>&1)
if echo "$out" | grep -qE "^FAIL|Traceback" || echo "$out" | grep -qE "^errors: \[.+\]$"; then fail=$((fail+1)); results+=("FAIL tests/setup_ui.py"); echo "$out" | tail -8; else results+=("ok   tests/setup_ui.py"); fi
# setup_flow: first run with the setup on
start; stop_app; NO_SETUP= app "" 127.0.0.1:18089
out=$(timeout 300 python3 tests/setup_flow.py 2>&1)
if echo "$out" | grep -qE "^FAIL|Traceback" || echo "$out" | grep -qE "^errors: \[.+\]$"; then fail=$((fail+1)); results+=("FAIL tests/setup_flow.py"); echo "$out" | tail -8; else results+=("ok   tests/setup_flow.py"); fi
pkill -f mock_dvr.py; stop_app
printf '%s\n' "${results[@]}"; echo "$fail failing"
exit $fail
