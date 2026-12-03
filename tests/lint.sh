#!/usr/bin/env bash
# Catches undefined names and similar slips: pyflakes on the built server (src/*.py are fragments), eslint on the page's script.
# Needs: python3 -m pip install pyflakes; npm (installs eslint into tests/lint/node_modules)
cd "$(dirname "$0")/.." || exit 1
fail=0
python3 -m pyflakes channels_lineup.py | grep -v "imported but unused" && fail=1
python3 -c "import re;s=open('src/ui.html').read();open('tests/lint/page.js','w').write('\n'.join(re.findall(r'<script>(.*?)</script>',s,re.S)))"
(cd tests/lint && { [ -d node_modules/eslint ] || npm install --silent --no-audit --no-fund >/dev/null; } && npx --no-install eslint page.js) || fail=1
rm -f tests/lint/page.js
[ $fail = 0 ] && echo "lint ok"
exit $fail
