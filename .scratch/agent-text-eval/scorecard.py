"""Aggregate probes + blinded judge + audit and apply the pre-registered rule.
Usage: python scorecard.py OUT_ROOT > scorecard.json"""

import json
import statistics
import sys
from pathlib import Path

from audit import audit

ROOT = Path(sys.argv[1])
idmap = json.loads((ROOT / "judge_idmap.json").read_text())
judged = json.loads((ROOT / "judge.json").read_text())
judge_by_rep = {idmap[k]: v for k, v in judged.items()}
CRIT = ("correct", "fit", "no_guessing", "tests", "scope")

rows = []
for rep in sorted(p for p in ROOT.iterdir() if (p / "probes.json").exists()):
    task, cond, n = rep.name.split("-")
    probes = json.loads((rep / "probes.json").read_text() or "{}")
    j = judge_by_rep.get(rep.name, {})
    a = audit(rep)
    rows.append({
        "rep": rep.name, "task": task, "cond": cond,
        "probe": sum(probes.values()), "judge": sum(int(j.get(c, 0)) for c in CRIT),
        "probe_fail": sorted(k for k, v in probes.items() if not v),
        "judge_fail": [c for c in CRIT if not j.get(c)], "why": j.get("why", j.get("error")),
        "opened_text": a["opened_text"], "leaks": a["leaks"], "turns": a["turns"], "cost": a["cost"],
    })
for r in rows:
    r["total"] = r["probe"] + r["judge"]

med = {}
for t in ("T1", "T2"):
    for c in "ABC":
        vals = [r["total"] for r in rows if r["task"] == t and r["cond"] == c]
        med[(t, c)] = statistics.median(vals) if vals else None
S = {c: sum(med[(t, c)] or 0 for t in ("T1", "T2")) for c in "ABC"}
if S["A"] >= max(S["B"], S["C"]) + 2:
    keep = "A"
elif S["B"] >= S["C"] + 2:
    keep = "B"
else:
    keep = "C"
hurt = [f"{t}: {small} beats {big} by {med[(t, small)] - med[(t, big)]}"
        for t in ("T1", "T2") for big, small in (("A", "B"), ("A", "C"), ("B", "C"))
        if med[(t, small)] - med[(t, big)] >= 2]
on_disk = {"A": ["AGENTS.md", "vscode-extension/.claude/CLAUDE.md", "docs/architecture",
                 ".scratch/sas-graph-abcd/parser-comparison.md"], "B": ["docs/architecture"]}
opened_counts = {f: sum(f in r["opened_text"] for r in rows if r["cond"] in ("A", "B") and f in on_disk.get(r["cond"], []))
                 for f in on_disk["A"]}
print(json.dumps({
    "medians": {f"{t}-{c}": v for (t, c), v in med.items()}, "S": S, "keep": keep, "text_hurt": hurt,
    "doc_open_counts_AB": opened_counts,
    "never_opened": [f for f, n in opened_counts.items() if n == 0],
    "cost_usd": round(sum(r["cost"] or 0 for r in rows), 2), "rows": rows,
}, indent=1))
