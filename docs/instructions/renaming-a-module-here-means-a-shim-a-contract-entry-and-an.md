---
title: "Renaming a module here means a shim, a contract entry and an identity test"
kind: "instruction"
summary: "To rename a module here: rg every reference, git mv, leave a four-line re-export shim, add the new path to the owning component's module list before the old one, and pin identity in a test so the shim stays covered."
tags: [rename, modules, shims, coverage, components, spelling]
created: "2026-11-29T21:06:15.755Z"
updated: "2026-11-29T21:06:15.755Z"
---
Renaming a module in this project is a five-part change, and skipping any part fails a gate: the rename itself, a shim at the old path, the old and new paths in the owning component's module list, an identity test that executes the shim (or coverage falls to 0 %), and every reference in `src`, `tests`, `tools` and the live `docs/` pages. Done in that order, `git mv` plus a four-line shim breaks nothing that imported the old name.

```mermaid
flowchart LR
  A["rg the old name<br/>src tests tools docs"] --> B["git mv the module"]
  B --> C["shim at the old path:<br/>from .new import * + __all__"]
  C --> D["pyproject.toml ownership:<br/>old AND new path"]
  D --> E["identity test names<br/>every export"]
  E --> F["components check,<br/>coverage, mkdocs"]
```

## The commands

```bash
rg -n --pcre2 "\b(graphmath|mathformula|mathtools|rmath|tmath)\b" src tests tools docs
git mv src/xrdroot/graphmath.py src/xrdroot/graphmaths.py   # and every other reference
.venv/bin/python tools/components.py check                   # "No component owns xrdroot.graphmaths."
.venv/bin/python -m coverage run -p --source=src/xrdroot -m pytest -q -p no:cacheprovider tests/test_maths_shims.py
.venv/bin/python -m coverage combine && .venv/bin/python -m coverage report
```

The shim is the docstring that says it is one, one wildcard import, and `__all__ = list(_new.__all__)`; nothing else lives in it. The test imports *both* paths and asserts `getattr(old, name) is getattr(new, name)` for each exported name, which is also what stops the shim being skipped by the coverage gate.

## Traps

- `python tools/components.py check` reports the new module as unowned until `pyproject.toml`'s `[tool.xrdroot.components.modules]` list names it — put the new path **before** the old one so resolution prefers the real module, and keep the shim listed so it stays owned too.
- `pytest` finds renamed test files by pattern, but any test the contract names in `[tool.xrdroot.components.tests]` has to be edited with the rename.
- `fd`/`pathlib.rglob("*.py")` walks into `tools/tutorials/known_orders/rf408_RDataFrameToRooFit.py`, which is a *directory*: `IsADirectoryError`. Use `rg`, which skips it.
- A heredoc with nested `'"'"'` quoting inside `busybox sh -c '…'` produced a non-UTF-8 commit message. Write it to `/tmp/msg.txt` and `git commit -F` instead.
- ROOT's own names are data and must survive the sweep: `ROOT::Math`, `libMathCore`/`libMathMore`, `MathCore`/`MathMore` in `tools/maths_survey.py` and `tools/tutorials/api_coverage.py`; likewise C++'s `cmath` and `ROOT::Math`'s `rootmath`.
