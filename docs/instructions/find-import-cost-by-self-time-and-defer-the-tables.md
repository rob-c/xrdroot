---
title: "Find import cost by self-time, then defer the tables"
kind: "instruction"
summary: "Import cost hides inside other modules: sort `-X importtime` by self-time, then defer leggauss, lzma and statistics to first use — 777→772 modules and ~430 ms off."
tags: [performance, imports, bessel, lzma, statistics]
created: "2026-11-28T18:16:59.834Z"
updated: "2026-11-28T18:16:59.834Z"
---
Importing `xrdroot.pyroot` was doing three pieces of real work before any physics, and each was invisible in a plain `import xrdroot.pyroot` timing because it sat inside a module somebody else imported: **160 Gauss-Legendre nodes** for Bessel (61 ms), **`lzma`'s tables** (66 ms), and **`statistics` → `fractions` → `decimal`** (300 ms) reached through three inverse-normal calls. Made lazy where first used, they take the import from **777 to 772 modules** and about **430 ms off the summed self-times**.

```bash
# the three, found by self-time, not by cumulative time
env -u PYTHONDONTWRITEBYTECODE python -X importtime -c "import xrdroot.pyroot" 2>&1 \
  | rg "bessel|lzma|statistics|decimal"
rg -rn "statistics\." src/xrdroot | head          # three inverse-normal calls
rg -rn "leggauss|lzma\." src/xrdroot | head
```

```mermaid
flowchart LR
    A["import xrdroot.pyroot"] --> B["function/bessel: leggauss(160) 61 ms"]
    A --> C["compression: import lzma 66 ms"]
    A --> D["statistics 300 ms via 3 inv_cdf calls"]
    B --> E["_quadrature(): built on first Bessel call"]
    C --> F["_lzma(): imported by a block that needs it"]
    D --> G["import statistics inside the three functions"]
```

## Why self-time, not cumulative

Cumulative time names the module that *owns* the wait; the work is often three levels down — `decimal`'s 296 ms appears under `statistics`, which appears under a plotting helper. Sorting by **self** time puts the actual cost at the top.

## The two traps met on the way

A `ruff --fix` run **deleted the function-local `import statistics`** lines as unused once the module-level import was gone, leaving `F821` at each use — the fix is to re-add them and then re-run ruff to confirm, not to restore the module-level import. And a helper defined above the import block costs `E402`; the file's `__all__` has to move below the imports too.

## Where the remaining time is

`xrdroot.pycxx` (about 80 ms across `emit_module`, `translation`, `nodes`) is imported at module scope by `core/declared.py` for two names used only in a fallback lookup, and `xrdroot.drawable` costs 36 ms. Those are the next two, and they are the same shape of change.
