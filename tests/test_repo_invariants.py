"""Repository invariants, enforced here instead of written as agent instructions.

Allowlists record the baseline as found; they are ratchets: shrinking one is
always fine, growing one is a deliberate design decision for review, never a
fix for a red test.
"""

import ast
import importlib.util
import re
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "sas_graph"
TESTS = ROOT / "tests"


def _py_files(*dirs):
    return sorted(p for d in dirs for p in d.rglob("*.py"))


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _rule_modules():
    return sorted(p.stem for p in SRC.glob("rules_*.py"))


# --- The runtime core stays Python 3.8 compatible --------------------------
# The company SAS server is the deployment floor. Optional parser adapters may
# need newer Pythons or native wheels, but never as core requirements.

# Names whose use needs Python >= 3.9 at runtime. `ast.parse(feature_version=)`
# catches syntax only; these catch the common API slips. CI also runs 3.8.
_PY39_ATTRS = {"removeprefix", "removesuffix", "is_relative_to", "cache", "unparse"}
_PY39_MODULES = {"zoneinfo", "graphlib", "tomllib"}
_BUILTIN_GENERICS = {"list", "dict", "tuple", "set", "frozenset", "type"}


def _py38_violations(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 8))
    lazy = any(isinstance(n, ast.ImportFrom) and n.module == "__future__"
               and any(a.name == "annotations" for a in n.names) for n in tree.body)
    # Under postponed annotations, annotation subtrees are never evaluated.
    skip = set()
    if lazy:
        for n in ast.walk(tree):
            for ann in [getattr(n, "annotation", None), getattr(n, "returns", None)]:
                if ann is not None:
                    skip.update(id(x) for x in ast.walk(ann))
    out = []
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Attribute) and node.attr in _PY39_ATTRS:
            out.append(f"{path.name}:{node.lineno} .{node.attr}")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                if name.split(".")[0] in _PY39_MODULES:
                    out.append(f"{path.name}:{node.lineno} import {name}")
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id in _BUILTIN_GENERICS
        ):
            out.append(f"{path.name}:{node.lineno} {node.value.id}[...]")
    return out


def test_core_and_tests_are_python38_compatible():
    bad = [v for p in _py_files(SRC, TESTS) for v in _py38_violations(p)]
    assert not bad, "Python >= 3.9 constructs in a 3.8 core:\n" + "\n".join(bad)


# --- One runtime dependency, no graph database -----------------------------
# graph.json is the public contract for the CLI, the VS Code extension and LM
# tools; consumers may index it in memory, but the core needs no graph DB.

def _is_stdlib(top):
    if top in sys.builtin_module_names:
        return True
    names = getattr(sys, "stdlib_module_names", None)
    if names is not None:
        return top in names
    spec = importlib.util.find_spec(top)
    if spec is None or spec.origin in (None, "built-in", "frozen"):
        return spec is not None
    stdlib = sysconfig.get_paths()["stdlib"]
    return spec.origin.startswith(stdlib) and "site-packages" not in spec.origin


def test_core_imports_only_stdlib_and_pyyaml():
    bad = []
    for path in _py_files(SRC):
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Import):
                tops = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                tops = [(node.module or "").split(".")[0]]
            else:
                continue
            bad += [f"{path.name}:{node.lineno} {t}" for t in tops
                    if t not in ("yaml", "sas_graph") and not _is_stdlib(t)]
    assert not bad, "third-party import in the core:\n" + "\n".join(bad)


def test_declared_runtime_dependencies_are_only_pyyaml():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    deps = re.search(r"^dependencies\s*=\s*\[(.*?)\]", text, re.M | re.S).group(1)
    names = {re.split(r"[<>=!~\[ ]", d.strip().strip("\"'"))[0] for d in deps.split(",") if d.strip()}
    assert names == {"PyYAML"}, names


# --- Rule-module isolation -------------------------------------------------

# Baseline cross-rule imports. rules_macro_call dispatches nested blocks in a
# macro body; the others share small helpers. Do not add new pairs.
_ALLOWED_RULE_IMPORTS = {
    ("rules_libname", "rules_external_file"),
    ("rules_proc_export", "rules_external_file"),
    ("rules_proc_import", "rules_external_file"),
    ("rules_proc_sort", "rules_data_step"),
    ("rules_macro_call", "rules_data_step"),
    ("rules_macro_call", "rules_proc_import"),
    ("rules_macro_call", "rules_proc_sort"),
    ("rules_macro_call", "rules_proc_sql"),
}
_FORBIDDEN_FROM_RULES = {"run_pipeline", "cli"}


def _local_imports(path):
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.ImportFrom):
            if node.level and node.module:
                yield node.module.split(".")[0]
            elif node.level:
                for alias in node.names:
                    yield alias.name
            elif (node.module or "").startswith("sas_graph."):
                yield node.module.split(".")[1]


def test_rule_modules_import_no_new_rule_modules():
    rules = set(_rule_modules())
    found = set()
    bad = []
    for stem in rules:
        for mod in _local_imports(SRC / f"{stem}.py"):
            if mod in rules and mod != stem:
                found.add((stem, mod))
            if mod in _FORBIDDEN_FROM_RULES:
                bad.append(f"{stem} imports {mod}")
    bad += [f"{a} imports {b}" for a, b in sorted(found - _ALLOWED_RULE_IMPORTS)]
    assert not bad, "rule modules must stay isolated:\n" + "\n".join(bad)


# Macro bodies re-dispatch their blocks in rules_macro_call, guarded by
# repeated `proc_name not in {...}` sets. A PROC kind dispatched at top level
# but missing there degrades to evidence-only inside macros.
_TOP_LEVEL_ONLY_PROCS = {"export"}  # baseline gap; may only shrink (CI ratchet)


def test_macro_bodies_support_the_top_level_proc_kinds():
    pipeline = (SRC / "run_pipeline.py").read_text(encoding="utf-8")
    macro = (SRC / "rules_macro_call.py").read_text(encoding="utf-8")
    top = set(re.findall(r'proc_name == "(\w+)"', pipeline))
    guards = [frozenset(re.findall(r'"(\w+)"', g))
              for g in re.findall(r"proc_name not in \{([^}]*)\}", macro)]
    assert guards and len(set(guards)) == 1, f"macro guards disagree: {guards}"
    assert top - guards[0] == _TOP_LEVEL_ONLY_PROCS, (
        f"wire into rules_macro_call (dispatch + every guard): {sorted(top - guards[0] - _TOP_LEVEL_ONLY_PROCS)}"
    )


# "Expose unknowns": a dispatched PROC with no dataset option (SAS falls back
# to _LAST_ or errors) must leave a step or a finding, never vanish.
_SILENT_ON_BARE_PROC = {"sort", "import", "export"}  # baseline gap; may only shrink (CI ratchet)


def test_bare_dispatched_procs_are_never_silently_dropped():
    import json
    import tempfile

    from sas_graph.cli import main

    pipeline = (SRC / "run_pipeline.py").read_text(encoding="utf-8")
    silent = set()
    for proc in sorted(set(re.findall(r'proc_name == "(\w+)"', pipeline))):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "setup.sas").write_text("", encoding="utf-8")
            end = "quit" if proc == "sql" else "run"
            (t / "main.sas").write_text(f"proc {proc};\n{end};\n", encoding="utf-8")
            (t / "project.yaml").write_text(
                "main_program: main.sas\nsetup_file: setup.sas\nallowed_roots:\n  - .\noutput_dir: out\n",
                encoding="utf-8")
            main(["run", "--config", str(t / "project.yaml")])
            g = json.loads(next(t.glob("out/runs/*/graph.json")).read_text(encoding="utf-8"))
        steps = [n for n in g["nodes"] if n["type"] in ("Step", "SqlBlock")]
        if not steps and not g["findings"]:
            silent.add(proc)
    assert silent == _SILENT_ON_BARE_PROC, (
        f"newly silent: {sorted(silent - _SILENT_ON_BARE_PROC)}; "
        f"fixed (shrink the gap list): {sorted(_SILENT_ON_BARE_PROC - silent)}")


# --- Id minting and evidence go through GraphContext -----------------------

# Counter ids belong to GraphContext.next_*_id; dataset ids to dataset_id().
_CONTEXT_ONLY_PREFIXES = {"step", "edge", "finding", "dataset"}
# Baseline type-scoped ids that rule modules build themselves.
_ALLOWED_RULE_ID_PREFIXES = {
    "rules_external_file": {"externalfile"},
    "rules_libname": {"library"},
    "rules_macro_call": {
        "macrocall", "macroparam", "macroconflict", "macrodefinition",
        "macrosource", "unknownmacro", "macrocontract", "conditionalbranch",
    },
}


# Stages that run before a GraphContext exists scope their own finding ids.
_PRE_GRAPH_FINDING_MINTERS = {"config", "statements", "macro_state"}


def _fstring_prefixes(path):
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.JoinedStr) and node.values:
            head = node.values[0]
            text = getattr(head, "value", None)
            m = re.match(r"([a-z_]+):", text) if isinstance(text, str) else None
            if m:
                yield node.lineno, m.group(1)


def test_ids_are_minted_in_graph_model_or_allowlisted():
    bad = []
    for path in _py_files(SRC):
        if path.name == "graph_model.py":
            continue
        allowed = _ALLOWED_RULE_ID_PREFIXES.get(path.stem, set())
        for line, prefix in _fstring_prefixes(path):
            if prefix == "finding" and path.stem in _PRE_GRAPH_FINDING_MINTERS:
                continue
            if prefix in _CONTEXT_ONLY_PREFIXES or (
                path.stem.startswith("rules_") and prefix not in allowed
            ):
                bad.append(f"{path.name}:{line} mints '{prefix}:' id")
    assert not bad, "mint ids via graph_model.py (GraphContext / dataset_id):\n" + "\n".join(bad)


# Ticket 11: `evidence` is factory-only. Baseline sites that assign it both
# build the value through GraphContext.make_evidence.
_ALLOWED_EVIDENCE_ASSIGNERS = {"graph_model", "graph_schema", "rules_macro_call"}


def test_evidence_is_assigned_only_at_factory_sites():
    bad = []
    for path in _py_files(SRC):
        for node in ast.walk(_tree(path)):
            targets = node.targets if isinstance(node, ast.Assign) else []
            for t in targets:
                key = getattr(getattr(t, "slice", None), "value", getattr(t, "slice", None))
                if isinstance(t, ast.Subscript) and getattr(key, "value", key) == "evidence":
                    if path.stem not in _ALLOWED_EVIDENCE_ASSIGNERS:
                        bad.append(f"{path.name}:{node.lineno}")
    assert not bad, "assign evidence only via GraphContext.make_evidence:\n" + "\n".join(bad)


# Section 11.3: GraphContext holds no "current value of X" state beyond the
# structural libref/sort maps. A new field is a design change, not a cache.
_GRAPH_CONTEXT_FIELDS = {
    "main_programs", "setup_file", "run_id", "derivation_v1", "nodes", "edges",
    "findings", "_node_ids", "_step_counter", "_edge_counter",
    "_finding_counter", "_inactive_counter", "libref_map", "sort_by_of",
    "sort_by_at",
}


def test_graph_context_carries_no_new_state():
    from dataclasses import fields
    from sas_graph.graph_model import GraphContext

    assert {f.name for f in fields(GraphContext)} == _GRAPH_CONTEXT_FIELDS


# --- Test-suite conventions --------------------------------------------------

# Baseline gaps: covered only through run_pipeline tests today. Gap list:
# it may only shrink (CI ratchet).
_RULES_WITHOUT_DIRECT_TEST = {"rules_external_file", "rules_inactive"}


def test_every_rule_module_has_a_direct_test():
    imported = set()
    for path in TESTS.glob("test_*.py"):
        imported.update(_local_imports(path))
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.ImportFrom) and (node.module or "") == "sas_graph":
                imported.update(a.name for a in node.names)
    missing = set(_rule_modules()) - imported - _RULES_WITHOUT_DIRECT_TEST
    assert not missing, f"add tests/test_*.py importing: {sorted(missing)}"


# Baseline gap list (may only shrink; CI ratchet). The first two have no
# entry point; the next three call fixture-taking tests from demo();
# test_macro_contracts needs a private fixture excluded from the repo.
_NOT_STANDALONE = {
    "test_cli_queries.py", "test_graph_queries.py", "test_cli_validate.py",
    "test_manifest.py", "test_run_pipeline.py", "test_macro_contracts.py",
}


def test_every_test_file_runs_standalone():
    import os
    import subprocess

    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    bad = []
    for path in sorted(TESTS.glob("test_*.py")):
        if path.name in _NOT_STANDALONE or path.name == Path(__file__).name:
            continue
        if "__name__ == \"__main__\"" not in path.read_text(encoding="utf-8"):
            bad.append(f"{path.name}: no `if __name__ == \"__main__\":` entry point")
            continue
        r = subprocess.run([sys.executable, str(path)], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=300)
        if r.returncode:
            bad.append(f"{path.name}: exit {r.returncode}: {r.stderr.strip().splitlines()[-1:]}")
    assert not bad, "`python tests/<file>.py` must work:\n" + "\n".join(bad)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
