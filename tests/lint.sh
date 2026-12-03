#!/usr/bin/env bash
# Catches undefined names and similar slips: eslint on the page's script, the shared engine and the Node server.
# Needs: npm (installs eslint into tests/lint/node_modules)
cd "$(dirname "$0")/.." || exit 1
fail=0
W=tests/lint/work; rm -rf $W; mkdir -p $W/node
python3 -c "import re;s=open('src/ui.html').read();open('$W/page.js','w').write('\n'.join(re.findall(r'<script>(.*?)</script>',s,re.S)))"
cp src/engine.js $W/engine.js; cp server.js src/dvr_io.js $W/node/
(cd tests/lint && { [ -d node_modules/eslint ] || npm install --silent --no-audit --no-fund >/dev/null; } && npx --no-install eslint work) || fail=1
rm -rf $W
[ $fail = 0 ] && echo "lint ok"
exit $fail
