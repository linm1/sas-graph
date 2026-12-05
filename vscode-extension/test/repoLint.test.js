// Mechanical extension rules, enforced here instead of written as agent instructions.
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.join(__dirname, "..");
const OWN_SOURCES = [
  ...fs.readdirSync(path.join(ROOT, "src")).filter((f) => f.endsWith(".js")).map((f) => path.join("src", f)),
  path.join("media", "webview.js"),
];
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), "utf8");
// Line comments only; enough to ignore "instead of console.log" prose.
const code = (rel) => read(rel).replace(/^\s*\/\/.*$/gm, "");

test("lint: no console.log in shipped sources", () => {
  const bad = OWN_SOURCES.filter((rel) => /\bconsole\.log\s*\(/.test(code(rel)));
  assert.deepEqual(bad, []);
});

test("lint: shipped source files stay at or under 800 lines", () => {
  const bad = OWN_SOURCES.filter((rel) => read(rel).split("\n").length > 800);
  assert.deepEqual(bad, []);
});

test("lint: webview CSP script-src is nonce-based, never unsafe-inline", () => {
  const lines = read(path.join("src", "webviewPanel.js")).split("\n").filter((l) => l.includes("script-src"));
  assert.ok(lines.length > 0, "script-src directive not found");
  for (const line of lines) {
    assert.match(line, /'nonce-\$\{/);
    assert.doesNotMatch(line, /unsafe-(inline|eval)/);
  }
});

test("lint: every <script> tag in webview HTML carries the nonce", () => {
  const tags = read(path.join("src", "webviewPanel.js")).match(/<script\b[^>]*>/g) || [];
  assert.ok(tags.length > 0);
  for (const tag of tags) assert.match(tag, /nonce="\$\{scriptNonce\}"/, tag);
});
