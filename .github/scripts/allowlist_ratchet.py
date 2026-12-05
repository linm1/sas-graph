"""CI ratchet for tests/test_repo_invariants.py allowlists.

Gap lists record known debt and may only shrink: growing one to turn a red
test green fails CI. Exception lists may grow, but each growth is printed as
a warning so a reviewer sees the design change.

    python .github/scripts/allowlist_ratchet.py <base-ref>
"""

import ast
import subprocess
import sys

PATH = "tests/test_repo_invariants.py"
GAPS = ("_TOP_LEVEL_ONLY_PROCS", "_SILENT_ON_BARE_PROC", "_RULES_WITHOUT_DIRECT_TEST", "_NOT_STANDALONE")
EXCEPTIONS = ("_ALLOWED_RULE_IMPORTS", "_ALLOWED_RULE_ID_PREFIXES", "_PRE_GRAPH_FINDING_MINTERS",
              "_ALLOWED_EVIDENCE_ASSIGNERS", "_GRAPH_CONTEXT_FIELDS")


def lists(text):
    out = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                value = ast.literal_eval(node.value)
            except ValueError:
                continue
            if isinstance(value, dict):  # name -> set: flatten to pairs
                value = {(k, v) for k, vs in value.items() for v in vs}
            out[node.targets[0].id] = set(value)
    return out


def main(base):
    shown = subprocess.run(["git", "show", f"{base}:{PATH}"], capture_output=True, text=True)
    if shown.returncode:
        print(f"no {PATH} at {base}; nothing to ratchet")
        return 0
    old, new = lists(shown.stdout), lists(open(PATH, encoding="utf-8").read())
    failed = False
    for name in GAPS + EXCEPTIONS:
        if name not in old:  # a list introduced in this change sets its baseline
            continue
        grown = new.get(name, set()) - old[name]
        if not grown:
            continue
        if name in GAPS:
            failed = True
            print(f"::error file={PATH}::{name} grew by {sorted(grown)}; gap lists may only shrink. Fix the gap instead.")
        else:
            print(f"::warning file={PATH}::{name} grew by {sorted(map(str, grown))}; reviewer: confirm this design change.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "origin/main"))
