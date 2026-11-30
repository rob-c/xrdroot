---
title: "Land a core class in one turn: module, SUBMODULES, __all__, aimed coverage"
kind: "instruction"
summary: "A pyroot/core class lands in one turn: module file with __all__, its name in SUBMODULES, then `pytest --cov=xrdroot.pyroot.core.<mod> --cov-report=term-missing` to clear the last branch in seconds."
tags: [pyroot, core, coverage, workflow, exports]
created: "2026-11-30T07:26:59.885Z"
updated: "2026-11-30T07:26:59.885Z"
---
A new ROOT class in `pyroot/core` is three edits and one command: the module file, its name in the `SUBMODULES` tuple in `src/xrdroot/pyroot/core/__init__.py`, the names in that module's `__all__`, then a coverage run aimed at the new file alone. Doing all four in one bash call is what made `TSystem`/`TRint`/`TPluginManager` and `THnSparseD` land in a single turn each.

```bash
cat > src/xrdroot/pyroot/core/sparse.py <<'PY'
__all__ = ["THnSparseD"]
class THnSparseD: ...
PY
python - <<'PY'
import pathlib
p = pathlib.Path("src/xrdroot/pyroot/core/__init__.py")
p.write_text(p.read_text().replace('    "systemsession",', '    "systemsession",\n    "sparse",', 1))
PY
PYTHONPATH=$PWD/src pytest -q --cov=xrdroot.pyroot.core.sparse --cov-report=term-missing tests/test_pyroot_hnsparse.py
set -o pipefail && ruff check src tests tools && mypy && git commit -am "feat: ..." && git push origin HEAD:main
```

```mermaid
flowchart LR
    A["write pyroot/core/sparse.py with __all__"] --> B["add \"sparse\" to SUBMODULES in pyroot/core/__init__.py"]
    B --> C["core._gather imports it -> xrdroot.pyroot.THnSparseD"]
    C --> D["pytest --cov=xrdroot.pyroot.core.sparse --cov-report=term-missing"]
    D -->|"line reported missing"| E["add the one test for that branch"]
    D -->|"100.00%"| F["ruff && mypy && commit && push"]
```

## Aim the coverage at the new file, not at the suite

The full two-part gate takes minutes and, on a loaded host, gets killed. `--cov=xrdroot.pyroot.core.sparse --cov-report=term-missing` reports the exact missing line — `60-61` was an unwritten `except OSError` branch in `MakeDirectory`, cleared by one test writing a file where a directory must go. The repo's `cov-fail-under=100` still fires, so the run is honest about that one module while costing two seconds.

## What the two landings established

`TSystem` answers paths, directories and environment variables for real and **records** `Exec` rather than spawning a shell a library must not spawn; `TRint` keeps the history and hands each line to whatever interpreter it was given; `TPluginManager` resolves only the table it was told about, never `dlopen`. `THnSparseD` stores a map from the bin tuple to the content and builds the dense array in `Projection`, with ROOT's under- and overflow bin on every axis (`nbins + 2` per axis) and `ValueError` when the coordinate count disagrees with `ndims`.
