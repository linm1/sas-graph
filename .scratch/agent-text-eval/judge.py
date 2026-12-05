"""Blinded judging. Usage: python judge.py OUT_ROOT
Sanitizes each diff, shuffles under random ids, asks a separate model for the
five-criterion score, and writes OUT_ROOT/judge.json (id map kept apart)."""

import json
import os
import random
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

EVAL = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1])
JUDGE_MODEL = "claude-opus-5-5"
REDACT = re.compile(r"CLAUDE(\.md)?|AGENTS(\.md)?|\bADR[- ]?\d*|docs/architecture[^\s]*|"
                    r"\b[0-9a-f]{7,40}\b|claude/[\w-]+|condition|cond[ABC]\b", re.I)


def sanitize(patch):
    out, keep = [], True
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            keep = not re.search(r"\.md\b", line)
            line = re.sub(r"index [0-9a-f]+\.\.[0-9a-f]+", "", line)
        if line.startswith("index "):
            continue
        if keep:
            out.append(REDACT.sub("[x]", line))
    return "\n".join(out)


def judge(task_text, diff):
    prompt = (EVAL / "judge_prompt.md").read_text() + "\n\n## Task\n" + task_text + \
        "\n\n## Diff\n```diff\n" + (diff or "(empty diff)")[:120000] + "\n```\n"
    drop = {"CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_REMOTE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION",
            "CLAUDE_CODE_TEE_SDK_STDOUT", "CLAUDE_CODE_CHILD_NOTES_DIR", "CLAUDE_CODE_MESSAGING_SOCKET"}
    env = {k: v for k, v in os.environ.items() if k not in drop}
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(
            ["claude", "-p", prompt, "--model", JUDGE_MODEL, "--setting-sources", "project",
             "--strict-mcp-config", "--no-session-persistence", "--output-format", "json",
             "--disallowedTools", "Bash Read Edit Write Grep Glob Agent WebFetch WebSearch"],
            cwd=empty, env=env, capture_output=True, text=True, timeout=900)
    text = json.loads(r.stdout)["result"]
    return json.loads(re.search(r"\{.*\}", text, re.S).group(0))


if __name__ == "__main__":
    reps = sorted(p for p in ROOT.iterdir() if (p / "diff.patch").exists())
    random.SystemRandom().shuffle(reps)
    blind = {secrets.token_hex(4): rep for rep in reps}
    (ROOT / "judge_idmap.json").write_text(json.dumps({k: v.name for k, v in blind.items()}, indent=1))
    scores = {}
    for bid, rep in blind.items():
        task = rep.name.split("-")[0]
        diff = sanitize((rep / "diff.patch").read_text(errors="replace"))
        (ROOT / f"blind_{bid}.diff").write_text(diff)
        try:
            scores[bid] = judge((EVAL / "tasks" / f"{task}.md").read_text(), diff)
        except Exception as exc:
            scores[bid] = {"error": str(exc)[:300]}
        print(bid, json.dumps(scores[bid]), flush=True)
    (ROOT / "judge.json").write_text(json.dumps(scores, indent=1))
