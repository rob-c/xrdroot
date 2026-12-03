---
title: "The workbench's subprocess-driven code is invisible to pytest's coverage tracer"
kind: "discovery"
summary: "The Qt workbench tests drive a subprocess, so an in-process coverage tracer scores their committed code 0% - the repo-wide 100% gate needs subprocess coverage"
tags: [coverage, qtbench, subprocess, gui, gates]
created: "2026-12-02T13:39:09.784Z"
updated: "2026-12-02T13:39:09.784Z"
---
The Qt workbench and its panels (`src/xrdroot/gui/qtbench/`, `gui/bench/`,
`gui/browser/qt.py`) report **0%–77% coverage in an in-process pytest run** —
about 1,800 missed statements — while every one of their tests passes. The
tests drive a real `xrdroot view` window in a **subprocess** (via
`tests/qtbenchsupport.py`), and the parent pytest process's coverage tracer
never sees code that runs in the child. The same shape explains part of the
glviewer family's coverage profile: `gui/glviewer/view.py` runs JavaScript on
a Qt WebEngine page, and only the harness side is traced.

```text
pytest (tracer attached) -----> test passes -----> window's code at 0%
     └── subprocess: xrdroot view / qtbenchsupport driver
             (its imports and Qt loop are invisible to the tracer)
```

The consequence for the repo-wide gate: after the workbench commits
(`d66f1bb1`, `a4404dd9`), `pytest --cov=xrdroot` cannot reach 100% by
construction — roughly 1,800 statements of committed, tested code are outside
the tracer's reach, before any fit-convergence deficit is counted. The
recorded 26-statement baseline predates those commits.

## What to do

Either the child processes must self-report coverage (set
`COVERAGE_PROCESS_START` for the subprocesses and add a `.pth`/sitecustomize
that calls `coverage.process_startup()`, then combine the child data files
with the parent's), or the gate's measurement must acknowledge
subprocess-driven code some other reviewed way. Until then, judge extraction
work by the files it touches: every wrapper and engine module this repository
now ships is at 100% in-suite, and the misses concentrate in the qtbench tree
and the fit-convergence failures' lines, both outside any extraction's diff.
