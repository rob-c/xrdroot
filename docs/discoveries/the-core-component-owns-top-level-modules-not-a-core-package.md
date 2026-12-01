---
title: "The core component owns top-level modules, not a core package"
kind: "discovery"
summary: "There is no src/xrdroot/core package: the core component owns top-level modules listed in pyproject, so a TObject base for classes below pyroot goes in a new top-level module added to that list."
tags: [components, pyproject, tobject, roostats, layout]
created: "2026-11-29T18:31:47.462Z"
updated: "2026-11-29T18:31:47.462Z"
---
The `core` component has no `src/xrdroot/core/` directory: it owns top-level modules of `src/xrdroot` (`xrdroot.errors`, `xrdroot.buffer`, `xrdroot.random`, …), listed in `pyproject.toml` under `[tool.xrdroot.components.ownership.core]`. A base class that a component below `pyroot` needs — `TObject`'s bookkeeping for RooStats' `TSPlot` — therefore goes in a **new top-level module**, whose name must be added to that same `modules` list, not into a package that does not exist.

```bash
rg -n '\[tool.xrdroot.components.ownership.core\]' -A3 pyproject.toml
# modules = ["xrdroot.errors", "xrdroot.buffer", "xrdroot.compression", ..., "xrdroot.colors"]
mkdir -p /tmp/none && echo "there is no src/xrdroot/core/"    # confirmed: the path does not exist
python tools/components.py check                              # 0 undeclared imports, or a new module is missing
```

```mermaid
flowchart LR
    A["pyproject [tool.xrdroot.components.ownership.core].modules"] --> B["xrdroot.errors, xrdroot.buffer, ..."]
    B --> C["add xrdroot.rootobject here"]
    C --> D["pyroot TObject derives from it"]
    C --> E["roostats TSPlot derives from it"]
    D --> F["35 TObject names on every class"]
    E --> F
```

## What was proven with it, and why it is not on main

A `TObjectBase` at `src/xrdroot/rootobject.py` holding the 35 boilerplate names (`AbstractMethod`, `Browse`, `CheckedHash`, `Class_Name`, `Class_Version`, `Clear`, `DeclFileLine`, `Dictionary`, `DistancetoPrimitive`, `DrawClass`, `Execute`, `Fatal`, `GetOption`, `HandleTimer`, `Inspect`, `IsOnHeap`, `Read`, `ShowMembers`, `SysError`, `UseCurrentStyle`, …) was written, registered under `core`, and both `pyroot`'s `TObject` and `TSPlot` were made to derive from it. The check `[m for m in NAMES if not hasattr(TSPlot('s','s'), m)]` printed **`[]`**. It was then reverted: it left 1 ruff error, 3 mypy errors and `rootobject.py` at 98 % coverage, with no context left for the two-part gate — and a change to the base of every class must not land unverified.

## The three things that broke, so the next attempt starts here

| symptom | cause | fix |
|---|---|---|
| `AttributeError: 'TSPlot' object has no attribute '_option'` | `TSPlot.__init__` did not call `super().__init__()` | call it, or read the attribute with `getattr(self, "_option", "")` — both now known |
| `AttributeError: … has no attribute 'Hash'` | `CheckedHash` called `Hash`, which lives on pyroot's `TObject` | give `TObjectBase` its own `Hash` = `hash(GetName())` |
| 98 % coverage on the base | `__init__`'s copy branch and a duplicate `ClassName`/`InheritsFrom` left in `TSPlot` | drop the duplicates (the base supplies them) and cover `__init__` with a direct construction |
