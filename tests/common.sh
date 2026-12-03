# Test helpers (need: node 18+, python3 for the mock DVR, pip install playwright && playwright install chromium)
# usage: source tests/common.sh; start [env for the mock DVR] [env for the app]; python3 tests/e2e.py
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="node $HERE/../server.js"
export DATA_DIR=/tmp/ld
stop_app(){ pkill -f "server.js .*--port 18090" 2>/dev/null; pkill -f channels_lineup.py 2>/dev/null; sleep .3; }
# start the app (already-built args after the env), then wait until it answers
app(){ (env $1 NO_SETUP=${NO_SETUP-1} $APP "${@:2}" --port 18090 --no-browser > /tmp/s.log 2>&1 &)
  for i in $(seq 1 50); do curl -s -o /dev/null localhost:18090/local/config && return 0; sleep .1; done; echo "app didn't start:"; cat /tmp/s.log; }
start(){ pkill -f mock_dvr.py; pkill -f big_dvr.py; stop_app; sleep .2; rm -rf /tmp/ld /tmp/extra.json /tmp/fail_* /tmp/events.json /tmp/puts.jsonl; mkdir -p /tmp/ld
  (env $1 python3 "$HERE/../src/mock_dvr.py" >/dev/null 2>&1 &)
  for i in $(seq 1 50); do curl -s -o /dev/null localhost:18089/devices && break; sleep .1; done
  app "$2" 127.0.0.1:18089; }
