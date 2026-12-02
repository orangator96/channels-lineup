# Test helpers (need: python3, pip install playwright && playwright install chromium)
#   source tests/common.sh; start; python3 tests/parity.py; start; python3 tests/e2e.py
# usage: source common.sh; start [env for mock]
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HERE/../channels_lineup.py"
export LINEUP_DATA_DIR=/tmp/ld
start(){ pkill -f mock_dvr.py; pkill -f big_dvr.py; pkill -f channels_lineup.py; sleep .5; rm -rf /tmp/ld /tmp/extra.json /tmp/fail_* /tmp/events.json /tmp/puts.jsonl; mkdir -p /tmp/ld
  (env $1 python3 "$HERE/../src/mock_dvr.py" >/dev/null 2>&1 &); sleep 1
  (env $2 python3 $APP 127.0.0.1:18089 --port 18090 --no-browser > /tmp/s.log 2>&1 &); sleep 1.2; }
