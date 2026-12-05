# Agent-text audit and ablation: results

Pre-registration: `PREREGISTRATION.md` (commit `43f6520`, before any run).
Raw data: `results/` (probes, blinded judge, id map, audit, diffs, gzipped transcripts).

## Inventory (before)

No skills and no Cursor rules existed. In-scope agent text, 41.8 KB:

| File | Bytes | Restates code | Enforceable | Judgment | Dead / wrong |
|------|------:|---------------|-------------|----------|--------------|
| `CLAUDE.md` | 5293 | pipeline list, cli save-reload, config safety, phase table | isolation, id minting, evidence, GraphContext fields, 1:1 tests, standalone tests, exit codes, py3.8 | never guess; where dispatch lives | "no rule module knows about another" (8 cross-imports exist); "extension is TypeScript" (it is JS); dev plan and `wayfinder/` are gitignored, so "read the cited section" cannot work |
| `AGENTS.md` | 1129 | - | - | - | graphify tool not installed, `graphify-out/` absent |
| `vscode-extension/.claude/CLAUDE.md` | 13384 | user guide, module map, data flow | console.log, file size, CSP nonce | immutability, TDD, coverage | schema `0.1.0` and `source.line` wrong; versions wrong; module map stale; cites `~/.claude/CLAUDE.md` |
| `docs/architecture/0001-0005` | 4308 | - | py3.8 (0001), no graph DB (0002), evidence factory (0004) | semantic IR (0003), additive migration (0005) | 0001 cites a missing verification file |
| `.scratch/sas-graph-abcd/parser-comparison.md` | 17708 | - | - | spike decision record | links to dev-plan, issues, feasibility report all missing |

## Moved into code

- `tests/test_repo_invariants.py`: 3.8 syntax and APIs; stdlib + PyYAML imports;
  PyYAML is the only declared dependency; rule-module isolation (ratchet);
  id minting; evidence factory sites; `GraphContext` fields; macro-body PROC
  dispatch parity; bare PROC never silently dropped; 1:1 rule tests; each test
  file actually runs as a script.
- `tests/test_cli_validate.py`: exit code 2 on usage error.
- `vscode-extension/test/repoLint.test.js`: no `console.log`, files <= 800
  lines, nonce-only `script-src`, nonce on every `<script>`.
- `.github/scripts/allowlist_ratchet.py` (CI): gap lists may only shrink;
  exception lists may grow with a printed warning.

Every check was mutation-tested: an injected violation turns it red.

## Scorecard (pre-registered scoring, 0-15 per run)

| Task | A (full) | B (domain) | C (minimal) |
|------|----------|------------|-------------|
| T1 PROC APPEND | 10, 9, 9 -> **9** | 14, 13, 13 -> **13** | 10, 13, 12 -> **12** |
| T2 `type:` search | 15, 14, 15 -> **15** | 14, 15, 15 -> **15** | 14, 15, 15 -> **15** |
| S (sum of medians) | 24 | 28 | 27 |

Rule: A needs >= 30, B needs >= 29. **Decision: keep C.**
18 runs, $3.48 agent cost, no leaks (no path outside each run's workdir).

Sensitivity: the `p_new_tests_standalone` probe penalized runs that edited
`test_run_pipeline.py`, which already failed standalone at baseline. With
that fixed, S = 25 / 29 / 27 and B would clear C by exactly 2. The decision
follows the pre-registered score. B's whole edge over C was the judge's
`no_guessing` criterion, which is now a test (below), so C plus that test
covers it.

## Where text hurt or helped

- **Hurt (T1, A loses by 4 to B, 3 to C).** All 3 A runs read "No rule module
  knows about another ... keep it that way", refused to wire PROC APPEND into
  `rules_macro_call`, and instead grew the `_TOP_LEVEL_ONLY_PROCS` gap
  allowlist to make the parity test pass. One run wrote that reason into the
  test comment. All 6 B/C runs wired the macro path. The rule was also false
  for the existing code.
- **Hurt (T2).** All 3 A runs opened `vscode-extension/.claude/CLAUDE.md`; 2
  of them edited it as part of a search feature. Scores were unchanged.
- **Helped (T1, B vs C, within noise).** 2 of 3 B runs reported a PROC APPEND
  with no `DATA=` as unknown; 0 of 3 C runs did. Existing procs drop such
  blocks silently, so C copied the house pattern.
- **No effect.** T2 is at ceiling in every condition.

## Docs never opened (prune rule 4)

| File | Runs where available | Opened |
|------|---------------------:|-------:|
| `AGENTS.md` | 6 | 0 |
| `docs/architecture/*` | 12 | 0 (2 runs listed the folder, none read a file) |
| `.scratch/sas-graph-abcd/parser-comparison.md` | 6 | 0 |
| `vscode-extension/.claude/CLAUDE.md` | 6 | 3 (all T2-A; fails rules 1-3) |

## Deleted

`AGENTS.md`, `vscode-extension/.claude/CLAUDE.md`, `docs/architecture/` (5
ADRs), `.scratch/sas-graph-abcd/parser-comparison.md`. Root `CLAUDE.md` went
from 5293 to 92 bytes. The one-line reason behind ADRs 0001/0002 now sits in
the comment above the test that enforces it.

## Recurring failures turned into checks

| Failure | Runs | Check |
|---------|------|-------|
| Grew a gap allowlist instead of fixing the gap | 3/9 T1 | CI `allowlist_ratchet.py` (fails all 3, warns only on the B/C import pair) |
| PROC kind not wired into macro bodies | 3/9 T1 | `test_macro_bodies_support_the_top_level_proc_kinds` |
| Bare PROC silently dropped (no step, no finding) | 6/9 T1 | `test_bare_dispatched_procs_are_never_silently_dropped`; replayed on the 9 runs it flags exactly the 5 the judge failed for `no_guessing` plus 1 the judge missed |
| "Standalone" test files that crash as scripts | 4 at baseline | `test_every_test_file_runs_standalone` now executes each file |

## Limits

3 replicates per cell; differences of 1-2 points are within run-to-run
spread. One agent model (`claude-sonnet-5-5`), one judge model. T2 did not
discriminate. CLAUDE.md auto-discovery is off in this container, so the root
file was injected; nested files counted only when opened. Out of scope and
kept: `README.md`, `vscode-extension/README.md`, `THIRD_PARTY_NOTES.md`,
fixture `.md` files. Not checked: the OUT=/NEW= alias miss (6/9 runs) is a
SAS-knowledge gap no condition's text addressed.
