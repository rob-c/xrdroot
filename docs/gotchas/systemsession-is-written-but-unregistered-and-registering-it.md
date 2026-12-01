---
title: "systemsession is written but unregistered, and registering it breaks 80 tests"
kind: "gotcha"
summary: "core/systemsession.py is not in the core FAMILIES tuple, so ROOT.TSystem still resolves to core/system.py; registering it fixes that module's 8 tests but takes the related suites from 7 failures to 17 plus 70 errors."
tags: [pyroot, core, families, systemsession, tsystem, registration]
created: "2026-11-30T10:19:56.135Z"
updated: "2026-11-30T10:19:56.135Z"
---
`src/xrdroot/pyroot/core/systemsession.py` defines `TSystem`, `TPluginHandler`, `TPluginManager`, `TRint` and `gSystem` and is **not** in the `FAMILIES` tuple of `src/xrdroot/pyroot/core/__init__.py`, so none of it is reachable: `ROOT.TSystem` still resolves to the older `core/system.py`, and 7 of that module's 8 tests fail on `origin/main` with `AttributeError: 'TSystem' object has no attribute 'AccessPath'`, `ROOT has TRint; xrdroot.pyroot does not yet`, `ROOT has TPluginManager`, `assert 256 == 0` for `Exec` and `assert -1 == 1` for `MakeDirectory`. Used directly, the module is complete: its own 8 tests pass and it is at 100 % line and branch (85 statements, 4 branches).

```text
pristine origin/main                    7 failed, 317 passed
+ "systemsession" in core FAMILIES     17 failed, 237 passed, 70 errors
```

## Why adding the one line is wrong

`_gather()` copies each family's `__all__` in tuple order, so a later module wins — which is what you want when replacing a class, and exactly why registering `systemsession` shadows `core/system.py` for every caller. The suites that mention `TSystem`/`gSystem`/`TRint`/`TPluginManager` go from 7 failures to 17 plus 70 errors. It is an unfinished *replacement*, not a forgotten registration; the decision to make is whether `core/system.py` is deleted and its ~300 passing tests moved, or whether `systemsession.py` is finished to match what the old module guarantees.

## How to see it

```bash
files=$(rg -l "TSystem|gSystem|TRint|TPluginManager" tests --type py | tr '\n' ' ')
PYTHONPATH=src python -m pytest -q $files --no-cov        # baseline on a clean checkout
# add "systemsession" to core/__init__.py's FAMILIES and rerun: the counts get much worse
PYTHONPATH=src python -m pytest -q tests/test_pyroot_systemsession.py --no-cov   # 7 failed, 1 passed
```

## The general trap

A module's own tests passing says nothing about whether `ROOT.<Name>` reaches it — and registering a module that shadows another is a migration, not a one-line fix. Check the blast radius with the name-sweep above before touching `FAMILIES`.
