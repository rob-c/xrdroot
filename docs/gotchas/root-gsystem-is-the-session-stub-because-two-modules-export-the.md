---
title: "ROOT.gSystem was the session stub, because two modules exported the same names"
kind: "gotcha"
summary: "Fixed: `gSystem` was systemsession's stub because it was gathered after system.py, failing 11 session tests and 8 cli_build fixtures; the fix and the TApplication/TRint question it uncovers are recorded."
tags: [pyroot, gsystem, tsystem, namespace, coverage, tapplication]
created: "2026-12-01T13:45:41.838Z"
updated: "2026-12-01T15:08:50.481Z"
---
`pyroot/core/systemsession.py` and `pyroot/core/system.py` both put `TSystem` and `gSystem` in `__all__`, and `pyroot/core/__init__.py` gathers the families in order — `system` at line 46, `systemsession` at line 50 — so the later one won and `ROOT.gSystem` was `systemsession`'s callable factory over its own stub `TSystem`. Every `ROOT.gSystem` answer became the stub's: `Load`, `GetPathInfo`, `GetIncludePath`, and `Exec`, which recorded instead of spawning. Eleven tests in `tests/test_pyroot_session.py` failed on it and eight `tests/test_cli_build.py` fixtures errored. Fixed here by dropping `gSystem` from `systemsession.__all__` (the module keeps its stub `TSystem`, which its own test constructs) and giving `system.TSystem` a `__call__` that returns `self`.

```mermaid
flowchart LR
  init["pyroot/core/__init__.py _gather(FAMILIES)"] --> sys["system.py: TSystem + gSystem = TSystem()"]
  init --> sess["systemsession.py: stub TSystem, TRint"]
  sys -->|"gSystem now wins"| ns["ROOT.gSystem"]
  sess -->|"no longer exports gSystem"| ns
  ns --> real["Load, GetPathInfo, Exec spawning, GetProcInfo"]
```

## What the fix moved

| test file | before | after |
|---|---|---|
| `tests/test_pyroot_session.py` | 11 failed | pass |
| `tests/test_pyroot_systemsession.py` | passed (own stub) | still passes — it constructs `R.TSystem()` itself |
| `tests/test_cli_build.py` | 8 fixture errors | pass |
| `test_cppyy.py`, `test_pycint_interactive_cli.py`, `test_pycint_session_unit.py`, `test_fit_backends.py`, `test_fit_histograms.py`, `test_minuit_contour_engine.py`, `test_pyroot_groot.py`, `test_pyroot_edges.py` | failing on the stub's answers | pass |

A subset run over `pyroot`, `pycint`, `cppyy`, `cint`, `cli`, `session` and `system` went from **90 failures to 17** on this change alone.

## The next one in the same place, which is a decision

`tests/test_pycint_application.py::test_g_application_is_the_t_rint_root_runs_a_macro_in` was hidden behind the same fixture error and now runs. It asserts `HOST.TApplication is HOST.TRint is TApplication`, with `TApplication` from `xrdroot.pycint.runtime.application`. Three classes claim the name: `plumbing`'s recorded stub, `systemsession.TRint` (the session: prompt, history, `ProcessLine`), and `pycint/runtime/application.TApplication` (the program: `Argc`/`Argv`, `restart`, `Terminate` raising `SystemExit`, `Run`, `InitializeGraphics`). `systemsession` now exports `TApplication = TRint`, so two of the three agree; the third is the translated program's own class, whose constructor is C++-shaped — `TApplication("root.exe", argc, argv)` — because the translator calls it from translated macros. Making all three one class merges those constructors, and which wins decides what `gApplication` is in a macro.
