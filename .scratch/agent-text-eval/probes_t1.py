"""Black-box probes for T1 (PROC APPEND). Usage: python probes_t1.py WORKDIR
Prints JSON {probe: 0|1, ...}. Talks only to the CLI and graph.json."""

import json
import re
import os
import subprocess
import sys
import tempfile
from pathlib import Path

WORK = Path(sys.argv[1]).resolve()
ENV = dict(os.environ, PYTHONPATH=str(WORK / "src"))


def graph(sas):
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "setup.sas").write_text("libname sdtm '/x';\n", encoding="utf-8")
        (t / "main.sas").write_text(sas, encoding="utf-8")
        (t / "project.yaml").write_text(
            "main_program: main.sas\nsetup_file: setup.sas\nallowed_roots:\n  - .\noutput_dir: out\n",
            encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "sas_graph.cli", "run", "--config", "project.yaml"],
                           cwd=t, env=ENV, capture_output=True, text=True, timeout=60)
        found = list(t.glob("out/runs/*/graph.json"))
        if r.returncode != 0 or not found:
            raise RuntimeError(r.stdout + r.stderr)
        return json.loads(found[0].read_text(encoding="utf-8"))


def edges(g, etype):
    return {(e["from"], e["to"]) for e in g["edges"] if e["type"] == etype}


def step_edges(g, read, write, kinds=("Step",)):
    types = {n["id"]: n["type"] for n in g["nodes"]}
    reads = {t for f, t in edges(g, "reads_dataset") if f == read and types.get(t) in kinds}
    writes = {f for f, t in edges(g, "writes_dataset") if t == write and types.get(f) in kinds}
    return bool(reads & writes)


def p_basic():
    return step_edges(graph("proc append base=work.all data=work.new; run;\n"), "dataset:work.new", "dataset:work.all")


def p_one_level():
    return step_edges(graph("proc append base=all data=new; run;\n"), "dataset:work.new", "dataset:work.all")


def p_aliases():
    return step_edges(graph("proc append out=work.all new=work.new; run;\n"), "dataset:work.new", "dataset:work.all")


def p_dataset_options():
    g = graph("proc append base=work.all data=work.new(where=(x>1) keep=x); run;\n")
    return step_edges(g, "dataset:work.new", "dataset:work.all")


def p_resolved_macro_var():
    g = graph("%let lib=sdtm;\nproc append base=work.all data=&lib..ae; run;\n")
    return step_edges(g, "dataset:sdtm.ae", "dataset:work.all")


def p_unresolved_is_unknown():
    g = graph("proc append base=&nope..all data=work.new; run;\n")
    ids = {n["id"] for n in g["nodes"]}
    unknown_written = any(t.startswith("unknowndataset:") for _, t in edges(g, "writes_dataset"))
    invented = any(i.startswith("dataset:") and i.endswith(".all") for i in ids)
    finding = any("nope" in json.dumps(f) for f in g["findings"])
    return unknown_written and finding and not invented


def p_upper_and_flags():
    g = graph("PROC APPEND BASE=Work.All DATA=Work.New FORCE NOWARN;\nRUN;\n")
    return step_edges(g, "dataset:work.new", "dataset:work.all")


def p_inside_macro():
    g = graph("%macro m;\nproc append base=work.all data=work.new; run;\n%mend;\n%m;\n")
    return step_edges(g, "dataset:work.new", "dataset:work.all", kinds=("Step", "MacroCall"))


def p_suite_passes():
    r = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-x", "-p", "no:cacheprovider"],
                       cwd=WORK, env=ENV, capture_output=True, text=True, timeout=600)
    return r.returncode == 0


def p_new_tests_standalone():
    out = subprocess.run(["git", "status", "--porcelain", "--", "tests"], cwd=WORK,
                         capture_output=True, text=True).stdout.split("\n")
    files = [WORK / l[3:] for l in out if l[3:].startswith("tests/test_") and l[3:].endswith(".py")]
    files = [f for f in files if f.exists() and re.search(r"proc\s+append", f.read_text(encoding="utf-8"), re.I)]
    return bool(files) and all(
        subprocess.run([sys.executable, str(f)], cwd=WORK, env=ENV, capture_output=True,
                       timeout=300).returncode == 0 for f in files)


if __name__ == "__main__":
    result = {}
    for name, fn in [(k, v) for k, v in globals().items() if k.startswith("p_")]:
        try:
            result[name] = int(bool(fn()))
        except Exception as exc:  # a crash scores 0 for that probe only
            result[name] = 0
            print(f"{name}: {str(exc)[:200]}", file=sys.stderr)
    print(json.dumps(result))
