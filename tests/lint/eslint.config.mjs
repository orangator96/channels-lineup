// Undefined names and similar slips in the page's script (extracted to page.js by tests/lint.sh)
import globals from "globals";
export default [{ files: ["page.js"], languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: { ...globals.browser } },
  rules: { "no-undef": "error", "no-redeclare": "error", "no-dupe-keys": "error", "no-unreachable": "error" } }];
