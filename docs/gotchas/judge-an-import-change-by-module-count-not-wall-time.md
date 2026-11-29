---
title: "Judge an import change by module count, not wall time"
kind: "gotcha"
summary: "Wall-clock import timings vary ±15% on a loaded box, so measure import changes by module count (777→658); and a lazy package __getattr__ that shadows a submodule changes the API, not just the imports."
tags: [performance, imports, measurement, fit, tmva]
created: "2026-11-28T17:56:36.996Z"
updated: "2026-11-28T17:56:36.996Z"
---
Wall-clock import timing on a loaded machine is useless for judging an import change — repeated `python -X importtime -c "import xrdroot.pyroot"` runs on this box vary by ±15 % (1.06 s, 1.22 s, 1.35 s for the same code), so a one-run "improvement" is noise. **The deterministic metric is how many modules get imported**, which does not move with load: `777` modules before a deferral, `658` after.

```bash
# deterministic: count the modules imported
python -X importtime -c "import xrdroot.pyroot" 2>&1 | rg -c "^import time:.*[|]"
# 777 on f2fcafe7

# noisy: never judge a change on one of these
for i in 1 2 3 4 5; do python -X importtime -c "import xrdroot.pyroot" 2>&1 | rg "xrdroot.pyroot$"; done
```

```mermaid
flowchart LR
    A["import change"] --> B["module count: deterministic"]
    A --> C["wall time: ±15% on a loaded box"]
    B --> D["777 -> 658 = real"]
    C --> E["1.06 / 1.22 / 1.35 s for one tree = noise"]
```

## What the two deferrals cost and bought

Making `core/mathtools.py` stop inheriting `tmva_genetic.IFitterTarget` (TMVA imported at the first genetic fit) and making `fit/__init__.py` lazy together removed **119 modules**. But the lazy `fit/__init__` **broke `xrdroot.fit.unbinned` as a module** — a from-import had been binding the module and then the function over it, and `__getattr__` returned only the function — dropping `fit/unbinned.py` to 17 % coverage and failing 5 fit tests.

So: keep `fit/__init__` eager, and land the `mathtools`/TMVA deferral alone. `TMVA::IFitterTarget` is an interface with a single method, so a local class satisfies it and `tools/components.py` plus `tests/test_pyroot_mathtools.py` guard the change.

## The rule

Measure an import change by **module count**, and test the public API it touches (`from xrdroot.fit import unbinned` must still be the function; `import xrdroot.fit.unbinned` must still be the module). A deferral that changes which object a name is has changed the API, not the imports.
