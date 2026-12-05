---
title: "A new PyROOT module needs its own package directory, or the per-task coverage gate fails"
kind: "gotcha"
summary: "Put a new PyROOT module in a new package directory: the per-task test gate measures the whole directory it sits in against fail_under = 100, so a module added beside uncovered siblings fails on their lines."
tags: [coverage, gates, pyroot, package-layout]
created: "2026-12-04T17:37:58.988Z"
updated: "2026-12-04T17:37:58.988Z"
---
A new PyROOT module belongs in a new package directory of its own (`src/xrdroot/pyroot/particles/` with `__init__.py`, `database.py`, `particle.py`, `phasespace.py`), not as a module beside existing ones, because the per-task test gate measures the whole directory the new file sits in and `[tool.coverage.report] fail_under = 100` in `pyproject.toml` then applies to every file there.

The gate is `--cov=$(dirname "$f")` for each untracked source file, then `coverage report --fail-under=100 --include=<the new files>`. The second command is correctly narrowed, but the first is not: `pytest --cov=src/xrdroot/pyroot/core` collects coverage for all of `pyroot/core`, and pytest-cov enforces `fail_under` itself at the end of the run, so it exits 1 on the 34% of `core` the new tests never touch - before the narrowed report is ever reached. The symptom is a green `51 passed` followed by `FAIL Required test coverage of 100.0% not reached. Total coverage: 34.51%`, with a term-missing table listing dozens of unrelated modules.

```mermaid
flowchart LR
  A[new file: pyroot/core/particles.py] --> B["--cov=src/xrdroot/pyroot/core"]
  B --> C[pytest-cov measures all of core]
  C --> D[fail_under=100 from pyproject]
  D --> E[exit 1 before the narrowed report]
  F[new file: pyroot/particles/particle.py] --> G["--cov=src/xrdroot/pyroot/particles"]
  G --> H[only the new package is measured]
  H --> I[100% reachable from the new tests]
```

## What to do

- Create a package directory for the new area and split it into modules by responsibility; a package `__init__.py` re-exporting `__all__` is what `SUBMODULES` in `src/xrdroot/pyroot/__init__.py` gathers, so add its name there (`LATER` if a macro rarely names it, `EAGER` if nearly every one does).
- Keep package data (here `pdg_table.tsv`) beside the modules that read it, through `files(__package__)`; hatchling carries package data in the wheel without extra config.
- Do not "fix" this by lowering `fail_under`, adding `--cov-fail-under=0`, or omitting siblings: the full-suite gate lives on that same setting.
