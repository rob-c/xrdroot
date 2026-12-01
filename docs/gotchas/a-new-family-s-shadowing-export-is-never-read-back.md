---
title: "A new family's shadowing export is never read back"
kind: "gotcha"
summary: "A later pyroot/core family's export silently replaces an earlier one, and only the tutorials suite reads it back — systemsession's factory gSystem cost 76 tutorials."
tags: [namespace, pyroot, gsystem, tutorials, shadowing]
created: "2026-11-30T20:05:47.668Z"
updated: "2026-11-30T20:05:47.668Z"
---
A new module under `pyroot/core` that exports a name an older family already exports silently replaces it in the ROOT namespace, and nothing reads the replacement back: `systemsession` (cd781bc5) exported `gSystem` as a *factory function*, `FAMILIES` order made it win over `system`'s oracle-checked instance, and 76 tutorials plus eleven session tests failed with `'function' object has no attribute 'AccessPathName'` — while the new module's own 8 tests passed, because they asserted the function's shape.

```mermaid
flowchart LR
    A["system.py<br/>gSystem = TSystem()"] --> C["the namespace:<br/>a later family's name wins"]
    B["systemsession.py<br/>def gSystem() -> TSystem"] --> C
    C --> D["ROOT.gSystem is a function;<br/>gSystem->AccessPathName dies in 76 tutorials"]
    C -. "the splice" .-> E["subclass the checked TSystem,<br/>export the instance"]
```

## What happens

`pyroot/core/__init__.py`'s `FAMILIES` gathers each module's `__all__` in order, and a later module's name wins. A new module that re-homes a ROOT global therefore replaces the old export at the moment it is added, whatever its shape — and the old global's consumers (every tutorial that writes `gSystem->AccessPathName(f)`) see the new, possibly incomplete object. The new module's own tests are written against its own shape, so they stay green and hide the replacement.

## What to do

- `rg '"NAME"' src/xrdroot/pyroot/core/__init__.py` — does an earlier family already export the name?
- The replacement must be *at least* the surface the old one had; when it is smaller, subclass the old class instead of rewriting it, and inherit every oracle-checked answer (`systemsession.TSystem` now sits on `system.TSystem` and adds only `AccessPath`, `IsDirectory`, `IsFile` and the recording `Exec`).
- Keep the shape ROOT has: `gSystem` is an object, not a factory — a macro writes `gSystem->AccessPathName(f)` and PyROOT writes `ROOT.gSystem.AccessPathName(f)`.
- Read the splice back outside the new module's own tests: one tutorial that uses the name (`python -m tools.tutorials run --only hist/hist006_TH1_bar_charts.C`) would have caught this in four seconds.
