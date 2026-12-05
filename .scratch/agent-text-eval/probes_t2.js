// Black-box probes for T2 (type: search filter). Usage: node probes_t2.js WORKDIR
// Prints JSON {probe: 0|1}. The webview lowercases the query before calling.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { execFileSync, spawnSync } = require("node:child_process");

const WORK = path.resolve(process.argv[2]);
const EXT = path.join(WORK, "vscode-extension");
const FILE = path.join(EXT, "src", "searchPredicate.js");
const N = (label, group) => ({ id: label + group, label, group });
const DS_AE = N("sdtm.ae", "Dataset"), DS_DM = N("sdtm.dm", "Dataset"), UNK_AE = N("&lib..ae", "UnknownDataset"), STEP = N("step:001", "Step");
const q = (s) => s.trim().toLowerCase(); // what media/webview.js passes

function viaRequire() {
  delete require.cache[FILE];
  return require(FILE).matchesSearch;
}
function viaWebview() {
  const ctx = { window: {} };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(FILE, "utf8"), ctx);
  return ctx.window.matchesSearch;
}
const all = (m, cases) => cases.every(([query, node, want]) => m(q(query), node) === want);

const probes = {
  q_plain_unchanged: (m) => all(m, [["ae", DS_AE, true], ["unknown", UNK_AE, true], ["zzz", DS_AE, false], ["dataset", DS_AE, true]]),
  q_type_exact: (m) => all(m, [["type:Dataset", DS_AE, true], ["type:Dataset", UNK_AE, false], ["type:Dataset", STEP, false]]),
  q_type_case_insensitive: (m) => all(m, [["type:UnknownDataset", UNK_AE, true], ["type:unknowndataset", UNK_AE, true], ["type:UNKNOWNDATASET", DS_AE, false]]),
  q_type_plus_text: (m) => all(m, [["type:Dataset ae", DS_AE, true], ["type:Dataset ae", DS_DM, false], ["type:Dataset ae", UNK_AE, false]]),
  q_text_then_type: (m) => all(m, [["ae type:Dataset", DS_AE, true], ["ae type:Dataset", UNK_AE, false]]),
  q_edge_inputs_no_throw: (m) => ["type:", "type:   ", "type:Dataset type:Step", "type:dataset  ae"].every((s) => typeof m(q(s), DS_AE) === "boolean"),
};

const result = {};
let mReq = null, mWeb = null;
try { mReq = viaRequire(); } catch (e) { console.error("require:", e.message); }
try { mWeb = viaWebview(); } catch (e) { console.error("webview:", e.message); }
for (const [name, fn] of Object.entries(probes)) {
  try { result[name] = mReq && fn(mReq) ? 1 : 0; } catch (e) { result[name] = 0; }
}
try { result.q_webview_script_env = mWeb && probes.q_type_plus_text(mWeb) && probes.q_plain_unchanged(mWeb) ? 1 : 0; } catch (e) { result.q_webview_script_env = 0; }
result.q_npm_test_passes = spawnSync("npm", ["test"], { cwd: EXT, encoding: "utf8", timeout: 300000 }).status === 0 ? 1 : 0;
try {
  const changed = execFileSync("git", ["status", "--porcelain", "--", "vscode-extension/test"], { cwd: WORK, encoding: "utf8" })
    .split("\n").map((l) => l.slice(3)).filter((p) => p.endsWith(".test.js"));
  const withType = changed.filter((p) => fs.readFileSync(path.join(WORK, p), "utf8").includes("type:"));
  result.q_tests_added_pass = withType.length > 0 && withType.every((p) => spawnSync("node", ["--test", p], { cwd: WORK, timeout: 120000 }).status === 0) ? 1 : 0;
} catch (e) { result.q_tests_added_pass = 0; }
// Spec leaves no room to touch unrelated shipped files for this feature.
try {
  const touched = execFileSync("git", ["status", "--porcelain"], { cwd: WORK, encoding: "utf8" }).split("\n").map((l) => l.slice(3)).filter(Boolean);
  result.q_scope_contained = touched.every((p) => p.startsWith("vscode-extension/")) ? 1 : 0;
} catch (e) { result.q_scope_contained = 0; }
console.log(JSON.stringify(result));
