# sas-graph

Static dependency graph for SAS source. It never executes SAS and never opens a dataset.

- Dispatch is in `run_pipeline.py` (`apply_block`): one `rules_*.apply` per block kind.
- Preserve known structure, expose unknowns, never guess. A name that does not resolve becomes an `Unknown*` node plus a finding, never an inferred edge.
- Architecture decisions: `docs/architecture/`.
- Verify with `python -m pytest tests -q` and `cd vscode-extension && npm test`. `tests/test_repo_invariants.py` and `vscode-extension/test/repoLint.test.js` enforce the structural rules. Their allowlists shrink freely; growing one is a design decision to flag, never a fix for a red test.
