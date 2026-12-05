"""Audit transcripts: which text files were opened, leaks, cost.
Usage: python audit.py OUT_ROOT  -> prints JSON per replicate."""

import json
import re
import sys
from pathlib import Path

TEXT = ["CLAUDE.md", "AGENTS.md", "vscode-extension/.claude/CLAUDE.md", "docs/architecture",
        ".scratch/sas-graph-abcd/parser-comparison.md", "README.md", "vscode-extension/README.md",
        "THIRD_PARTY_NOTES.md"]


def audit(rep):
    work = (rep / "workpath").read_text().strip()
    events = [json.loads(l) for l in (rep / "transcript.jsonl").read_text().splitlines() if l.strip()]
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    calls = [b for e in events if e.get("type") == "assistant"
             for b in e["message"].get("content", []) if b.get("type") == "tool_use"]
    blob = [json.dumps(c["input"]) for c in calls]
    opened = set()
    for c in calls:
        inp = c["input"]
        if c["name"] == "Read":
            targets = [inp.get("file_path", "")]
        elif c["name"] == "Grep":
            targets = [inp.get("path", "")]
        elif c["name"] == "Bash":
            # Only reading commands count; `ls docs/architecture` lists, it does not open.
            cmd = inp.get("command", "")
            cwd_ext = re.search(r"cd\s+vscode-extension\b", cmd)
            targets = []
            for seg in re.split(r"[;&|]+", cmd):
                if re.match(r"\s*(cat|head|tail|sed|less|more|grep|rg|awk|wc)\b", seg):
                    targets += [("vscode-extension/" + t if cwd_ext and t.startswith(".claude") else t)
                                for t in seg.split()[1:]]
        else:
            targets = []
        for t in targets:
            t = t.strip("'\"")
            for name in TEXT:
                if t == name or t.endswith("/" + name) or (name == "docs/architecture" and "docs/architecture/" in t
                                                          and t.endswith(".md")):
                    if name == "CLAUDE.md" and ".claude/CLAUDE.md" in t:
                        continue
                    opened.add(name)
    # Leak: any absolute path outside this replicate's workdir (system dirs aside).
    leaks = sorted({m for b in blob for m in re.findall(r"(/home/user[^\s\"']*|/root/\.claude[^\s\"']*|/tmp/claude-0[^\s\"']*)", b)
                    if not m.startswith(work)})
    return {
        "rep": rep.name, "turns": result.get("num_turns"), "cost": result.get("total_cost_usd"),
        "tools_seen": len(init.get("tools", [])), "skills": init.get("skills", []),
        "plugins": [p.get("name") for p in init.get("plugins", [])],
        "mcp": [s.get("name") for s in init.get("mcp_servers", [])],
        "opened_text": sorted(opened), "leaks": leaks, "n_tool_calls": len(calls),
    }


if __name__ == "__main__":
    for rep in sorted(p for p in Path(sys.argv[1]).iterdir() if (p / "transcript.jsonl").exists()):
        print(json.dumps(audit(rep)))
