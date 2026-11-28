---
title: "ROB is least trimmed squares, not a reweighting"
kind: "instruction"
summary: "ROOT's ROB is least trimmed squares: refit on the best fraction until the kept set settles, parse it without a word boundary, print \"Robust (h=…)\", and report χ² over all points."
tags: [fits, spectrum, robust, lts, tutorials]
created: "2026-11-28T23:55:06.900Z"
updated: "2026-11-28T23:55:06.900Z"
---
ROOT's `ROB` option is **least trimmed squares**, not an IRLS/Huber reweighting: it repeatedly refits on the best fraction of the points until the kept set stops changing. Implementing it removed the last `UNSUPPORTED` from both the `spectrum` and `fits` components — `fitLinearRobust.C` now runs (`UNSUPPORTED → DIFF`) and `legacy/spectrum` has none at all.

```bash
python -m xrdroot run ~/src/.xrdroot-scratch/rootsrc/tutorials/math/fit/fitLinearRobust.C
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 4 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out DIR --only math/fit/fitLinearRobust.C
# DIFF: Chi2 634838 against ROOT's 634848
```

```mermaid
flowchart LR
    A["Fit(f, \"QNROB=0.8\")"] --> B["parse ROB[=f] anywhere in the option string"]
    B --> C["trimmed(): refit, keep the best f of the points, repeat"]
    C --> D["chi2 over EVERY point at the trimmed minimum"]
    D --> E["result prints Linear / Robust (h=0.75)"]
```

## The three details that only come from comparing with ROOT

| detail | what went wrong without it |
|---|---|
| parse `ROB` **without** a word boundary | `QNROB=0.8` has `NROB`, so `\bROB` never matched and the fit silently ran plain: slope 2.30 instead of 3.0 |
| print `Linear / Robust (h=0.75)` as the minimiser | the tutorial's own banner differed on line 12 |
| χ² over **all** points, not the kept ones | ours said 117.5 where ROOT says 634848 — the trimmed subset's χ² is not the fit's χ² |

## What is left

The change is complete functionally but uncommitted: `pytest` green (14851 passed, plus two new tests), ruff and mypy clean, one partial branch at `src/xrdroot/fit/linear.py:70->79` (the `break` out of the trimming loop) not taken by the `ROB=1.0`-on-clean-data case. The tutorial's remaining DIFF is numerics only — χ² 634838 vs 634848, a 1.6e-5 difference in where the trimmed set settles.
