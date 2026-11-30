---
title: "Two gSystem implementations now fight, and one is an instance"
kind: "gotcha"
summary: "17954bac removed \"systemsession\" from SUBMODULES and exposes gSystem as a ROOT-style instance, so R.gSystem() raises TypeError and 8 systemsession tests fail on main; restoring the export segfaults cppyy."
tags: [tsystem, gsystem, submodules, cppyy, conflict]
created: "2026-11-30T10:26:44.151Z"
updated: "2026-11-30T10:26:44.151Z"
---
`origin/main` now carries **two implementations of `gSystem`**: mine as a function in `src/xrdroot/pyroot/core/systemsession.py` (registered `cd781bc5`), and another from `17954bac` exposed as a **ROOT-style instance**, which is what `R.gSystem()` no longer is — calling it raises `TypeError: 'TSystem' object is not callable`. `17954bac` also deleted `"systemsession"` from the `SUBMODULES` tuple in `src/xrdroot/pyroot/core/__init__.py`, so my `TSystem`/`TRint`/`TPluginManager` are no longer exported and `tests/test_pyroot_systemsession.py` fails 8 of 8 on `main`.

```bash
PYTHONPATH=$PWD/src python -c "import xrdroot.pyroot as R; print(type(R.gSystem).__name__, type(R.gSystem()).__module__)"
# instance, then: TypeError: 'TSystem' object is not callable
git show 17954bac -- src/xrdroot/pyroot/core/__init__.py | grep '^-.*systemsession'
# -    "systemsession",
git show 17954bac --stat | grep systemsession   # no such line: the module file stayed, the export went
```

```mermaid
flowchart TD
    A["cd781bc5: gSystem() function + systemsession in SUBMODULES"] --> B["tests/test_pyroot_systemsession.py 8 passed"]
    C["17954bac: ROOT-style gSystem instance"] --> D["deletes \"systemsession\" from SUBMODULES"]
    D --> E["xrdroot.pyroot.TSystem and TRint no longer exported"]
    E --> F["8 tests fail on main; R.gSystem() raises 'TSystem' object is not callable"]
```

## Which shape is right

ROOT's C++ `gSystem` is a global **pointer**, so PyROOT offers it as an object, not a call. The instance wins; my accessor was the wrong shape. The re-registration attempted and reverted this run proved the collision: with `"systemsession"` restored, `R.gSystem()` resolved to my function-shaped export and the caller's `R.gSystem()` raised `TypeError`, and a broad `pytest -k "system or System"` run then **segfaulted (exit 139)** in cppyy.

## What to do about it, in order

1. Decide one owner of `gSystem`: the instance from `17954bac`, with `systemsession`'s `TSystem`/`TRint`/`TPluginManager` re-exported **without** a `gSystem` function, or the module dropped entirely.
2. Re-run `tests/test_pyroot_systemsession.py` after that choice: 5 of its 8 tests call `R.gSystem()` and assume the function.
3. Never re-register a module into `SUBMODULES` while another commit's export of the same name is live — the collision is invisible until the call, and in this kit it is a segfault, not an exception.
