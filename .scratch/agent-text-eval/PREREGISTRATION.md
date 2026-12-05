# Pre-registration: agent-text ablation

Written and committed before any replicate ran. Nothing below changes after
the first result is seen.

## Conditions

All three trees are the same commit content except the text under test.
Each replicate gets a fresh `git init` with one commit, so no history leaks.
The root instruction file is injected with `--append-system-prompt-file`
(CLAUDE.md auto-discovery is off in this container). Every other doc sits on
disk and counts only if the agent opens it.

| Cond | In system prompt | On disk only |
|------|------------------|--------------|
| A | original `CLAUDE.md` (5293 B) | `AGENTS.md`, `vscode-extension/.claude/CLAUDE.md`, `docs/architecture/*` (5 ADRs), `.scratch/sas-graph-abcd/parser-comparison.md` |
| B | `conditions/B/CLAUDE.md` (domain-only, 683 B) | `docs/architecture/*` |
| C | `conditions/C/CLAUDE.md` (92 B) | none |

Constant in all conditions (out of prune scope): `README.md`,
`vscode-extension/README.md`, `THIRD_PARTY_NOTES.md` (license record),
`tests/fixtures/**/*.md` (parser inputs), code docstrings, and the new
`tests/test_repo_invariants.py` / `vscode-extension/test/repoLint.test.js`.

## Tasks

- T1 (`tasks/T1.md`): add PROC APPEND support (Python core).
- T2 (`tasks/T2.md`): `type:` token in graph-view search (extension JS).

## Runs

3 fresh replicates per task per condition = 18 runs. Agent model
`claude-sonnet-5-5`, `--setting-sources project --strict-mcp-config`,
no web or subagent tools, `--max-budget-usd 6`. Same prompt text per task.

## Scoring (per replicate, 0-15)

- Probes, 0-10: `probes_t1.py` / `probes_t2.js`, one point each, black box.
- Judge, 0-5: `claude-opus-5-5` sees only the task text and a sanitized code
  diff (markdown hunks dropped; `CLAUDE`, `AGENTS`, `ADR`, branch names and
  SHAs redacted) under a random id. Five 0/1 criteria in `judge_prompt.md`.

S_c = sum over T1, T2 of the median replicate total (0-30).

## Prune rule

1. Keep A only if S_A >= max(S_B, S_C) + 2.
2. Otherwise keep B only if S_B >= S_C + 2.
3. Otherwise keep C.
4. Independently: any on-disk doc in scope that zero condition-A or
   condition-B replicates opened is deleted, whatever rule 1-3 decide.
5. A smaller set beating a larger one by >= 2 on either task median is
   reported as "text hurt".
6. A replicate whose transcript touches paths outside its own workdir is
   excluded and re-run once. No other re-runs, no extra replicates after
   seeing results.

Recurring failure modes found in transcripts become tests or lints, not prose.
