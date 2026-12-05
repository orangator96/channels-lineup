// Undefined names and similar slips (tests/lint.sh copies the files here first): the page's script, the shared
// engine, and the Node server
import globals from "globals";
const rules = { "no-undef": "error", "no-redeclare": "error", "no-dupe-keys": "error", "no-unreachable": "error" };
export default [
  { files: ["work/page.js"], languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: { ...globals.browser, Engine: "readonly" } }, rules },
  { files: ["work/engine.js"], languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: { ...globals.browser, module: "writable" } }, rules },
  { files: ["work/node/*.js"], languageOptions: { ecmaVersion: 2022, sourceType: "commonjs", globals: { ...globals.node } }, rules },
];
