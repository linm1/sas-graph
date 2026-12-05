#!/usr/bin/env bash
# Usage: run_replicate.sh TASK COND REP BASE_COMMIT OUT_ROOT
# Builds a fresh single-commit repo for COND, runs one headless agent on TASK,
# and saves transcript + diff + probe scores under OUT_ROOT/TASK-COND-REP/.
set -euo pipefail
TASK=$1 COND=$2 REP=$3 BASE=$4 OUT_ROOT=$5
EVAL=$(cd "$(dirname "$0")" && pwd)
REPO=$(git -C "$EVAL" rev-parse --show-toplevel)
OUT="$OUT_ROOT/$TASK-$COND-$REP"
# Neutral path: the condition label must not appear in the agent's cwd.
WORK="$OUT_ROOT/w/$(od -An -N6 -tx1 /dev/urandom | tr -d ' \n')/sas-graph"
rm -rf "$OUT"; mkdir -p "$OUT" "$WORK"; echo "$WORK" > "$OUT/workpath"

git -C "$REPO" archive "$BASE" | tar -x -C "$WORK"
# Strip every in-scope agent text file, then add back this condition's set.
rm -rf "$WORK/CLAUDE.md" "$WORK/AGENTS.md" "$WORK/vscode-extension/.claude" \
       "$WORK/docs/architecture" "$WORK/.scratch"
case $COND in
  A) for f in CLAUDE.md AGENTS.md vscode-extension/.claude/CLAUDE.md docs/architecture .scratch/sas-graph-abcd/parser-comparison.md; do
       mkdir -p "$WORK/$(dirname "$f")"; git -C "$REPO" archive "$BASE" "$f" | tar -x -C "$WORK"; done ;;
  B) cp "$EVAL/conditions/B/CLAUDE.md" "$WORK/CLAUDE.md"
     git -C "$REPO" archive "$BASE" docs/architecture | tar -x -C "$WORK" ;;
  C) cp "$EVAL/conditions/C/CLAUDE.md" "$WORK/CLAUDE.md" ;;
esac
rmdir "$WORK/docs" 2>/dev/null || true
cd "$WORK"
git init -q
git add -A
GIT_AUTHOR_DATE=2026-01-01T00:00:00Z GIT_COMMITTER_DATE=2026-01-01T00:00:00Z \
  git -c user.email=eval@example.invalid -c user.name=eval commit -qm init
find . -path ./.git -prune -o -type f -print | sort | xargs sha256sum > "$OUT/tree.sha256"

# Fresh, isolated agent: no user settings/plugins/hooks, no MCP, no web, no subagents.
env -u CLAUDECODE -u CLAUDE_CODE_SESSION_ID -u CLAUDE_CODE_REMOTE_SESSION_ID \
    -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_CODE_TEE_SDK_STDOUT -u CLAUDE_CODE_CHILD_NOTES_DIR \
    -u CLAUDE_CODE_MESSAGING_SOCKET -u CLAUDE_CODE_SYNC_SESSION_REFS -u CLAUDE_CODE_SYNC_PLUGINS \
    -u CLAUDE_CODE_SYNC_SKILLS -u CLAUDE_CODE_DEBUG -u CLAUDE_ADDITIONAL_DIRECTORIES \
    PYTHONPATH="$WORK/src" \
  timeout 2400 claude -p "$(cat "$EVAL/tasks/$TASK.md")" \
    --append-system-prompt-file "$WORK/CLAUDE.md" \
    --setting-sources project --strict-mcp-config --no-session-persistence \
    --model claude-sonnet-5-5 --permission-mode acceptEdits \
    --allowedTools "Bash Read Edit Write Grep Glob" \
    --disallowedTools "Agent Task WebFetch WebSearch" \
    --max-budget-usd 6 --output-format stream-json --verbose \
    > "$OUT/transcript.jsonl" 2> "$OUT/agent.stderr" || echo "agent exit $?" >> "$OUT/agent.stderr"

git add -A >/dev/null 2>&1
git diff --cached > "$OUT/diff.patch"
git reset -q
if [ "$TASK" = T1 ]; then python "$EVAL/probes_t1.py" "$WORK"; else node "$EVAL/probes_t2.js" "$WORK"; fi \
  > "$OUT/probes.json" 2> "$OUT/probes.stderr"
echo "done $TASK-$COND-$REP $(cat "$OUT/probes.json")"
