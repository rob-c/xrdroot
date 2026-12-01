---
title: "The export tuple is FAMILIES, not SUBMODULES, and a stale name fails silently"
kind: "gotcha"
summary: "pyroot/core exports through FAMILIES now, not SUBMODULES: a module registered under the old name raises AttributeError at attribute lookup, not at import — check `R.Name.__module__`."
tags: [pyroot, core, families, exports, registration]
created: "2026-11-30T11:44:02.161Z"
updated: "2026-11-30T11:44:02.161Z"
---
The tuple that publishes `pyroot/core/*.py` names into `xrdroot.pyroot` is now called **`FAMILIES`**, not `SUBMODULES` — a commit between `cd781bc5` and `b892af09` renamed it, and a module registered under the old name exports nothing while raising nothing. The failure only appears later, as `AttributeError: ROOT has TRint; xrdroot.pyroot does not yet` from `pyroot/__init__.py:181`.

```bash
grep -n '^FAMILIES = (' -A3 src/xrdroot/pyroot/core/__init__.py    # the real list, in gather order
grep -n 'SUBMODULES' src/xrdroot/pyroot/core/__init__.py            # nothing: the name is gone
python -c "import xrdroot.pyroot as R; print(R.TRint.__module__)"    # xrdroot.pyroot.core.systemsession
```

```mermaid
flowchart LR
    A["write pyroot/core/systemsession.py with __all__"] --> B{"registered in the export tuple?"}
    B -->|"under SUBMODULES, the old name"| C["silently absent"]
    B -->|"under FAMILIES, the current name"| D["core gathers it; xrdroot.pyroot.TRint works"]
    C --> E["AttributeError: ROOT has TRint; xrdroot.pyroot does not yet"]
    E --> F["looks like a missing class, is a missing registration"]
```

## Why this cost an hour

Two agents edited `src/xrdroot/pyroot/core/__init__.py` within the same hours: one renamed the tuple and rewrote the file to 131 lines, the other (this session) added an entry by string-replacing `'    "sparse",'`, which then no longer existed — the replacement was a no-op that reported success because no assertion ran. So the class was written, tested and committed, and never gathered.

The check that would have caught it at once:

```bash
python -c "import xrdroot.pyroot as R; print(R.TRint.__module__)"
```

Run it before writing the tests, and again after the commit. `__module__` names `xrdroot.pyroot.core.<file>` when the export works; anything else, including an `AttributeError`, is a registration problem rather than a class problem.

## The shape collision underneath it

ROOT's `gSystem` is a **global pointer**, so PyROOT offers an instance and `R.gSystem()` raises `TypeError: 'TSystem' object is not callable`. Registering a function-shaped `gSystem` beside the instance made a broad `pytest -k "system"` run **segfault (exit 139)** inside cppyy. `TSystem` and `gSystem` stay with `core/system.py`; `TRint`, `TPluginHandler` and `TPluginManager` are in `core/systemsession.py`.
