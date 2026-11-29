---
title: "Single-file runs expose stand-ins the suite hides"
kind: "gotcha"
summary: "A test file run alone is a different program: it found the RooFit pave stand-in missing GetListOfLines/GetX1NDC and a fake `xrdroot.pyroot` without `__path__`, both hidden by suite ordering."
tags: [testing, roofit, pyroot, coverage, stand-ins]
created: "2026-11-28T23:52:41.206Z"
updated: "2026-11-28T23:52:41.206Z"
---
Running a test file **on its own** is a different program from running the suite, and it found four things the suite had been hiding: three gap in the RooFit pave stand-in and one in a test's fake ROOT package. All four only appear when nothing earlier in the session has imported the real object.

## What the single-file runs turned up

- `xrdroot/roofit/plot/params.py`'s `Pave` — the stand-in a frame keeps before the graphics layer makes a real `TPaveText` — answered `AddText`/`GetName`/`ClassName` and synthesised `Set*` setters, but had no `GetListOfLines`, no `Get*` read-back, and no NDC corners. The suite never noticed because it installs the real `TPaveText` through `set_pave` first (`PAVE[0]`). Fixed: `GetListOfLines()` wraps each stored string in a `_PaveLine` answering `GetTitle()` (the stored `lines` stay plain strings, which other tests compare), `__getattr__` answers `Get< attribute >` from the same table its setters write, and `GetX1NDC`/`X2`/`Y1`/`Y2` return the corners **in order** (`min`/`max` per axis) because `statOn` passes the top edge first.
- `tests/test_cint_cli.py`'s fake `xrdroot.pyroot` was a bare `types.ModuleType`. The C++ runtime imports `xrdroot.pyroot.core.collections` when a macro first touches a collection, which needs a `__path__`; in the suite that submodule was already in `sys.modules`, so the import never ran against the fake. Fixed: the fake copies the real package's `__path__`.

## How to find this class of bug

```text
for f in $(fd -e py "^test_.*\.py$" tests); do
  .venv/bin/python -m pytest -q -p no:cacheprovider "$f" >/dev/null || echo "FAILED $f"
done
```

That loop is also the coverage certificate's driver, so its failure log is free: any `FAILED` line is either a real break or a stand-in that only the suite's ordering supplies. Sort them by whether the *first* import in the file reaches the real object.
