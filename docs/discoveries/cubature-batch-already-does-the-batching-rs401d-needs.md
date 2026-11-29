---
title: "cubature_batch already does the batching rs401d needs"
kind: "discovery"
summary: "cubature_batch.adaptive_integrals already shares one integrand call across independent integrals with unchanged per-run arithmetic; wired into _cubature, rs401d stays at 300 s because most fit integrals are single-event calls."
tags: [roofit, integration, batching, rs401d, performance]
created: "2026-11-29T14:28:24.413Z"
updated: "2026-11-29T14:28:24.413Z"
---
`roofit/cubature_batch.py` already implements exactly the batching rs401d needs: `adaptive_integrals(func, lows, highs, count, eps_abs, eps_rel, max_pts, min_pts, size)` runs *count* independent adaptive integrals with one heap each and calls `func(groups, points)` once for all their pending boxes — "each group's convergence tests, evaluation count and floating-point sums match a separate vectorized ``adaptive_integral`` with the same options". So the per-event loop in `integration._cubature` can be replaced without inventing a lockstep driver.

```bash
# the driver that is already there (src/xrdroot/roofit/cubature_batch.py:68)
def adaptive_integrals(func, lows, highs, count, eps_abs=0.0, eps_rel=…, max_pts=None, size=0) -> list[CubatureResult]
# func(groups, points) -> one value per point; groups is the integral each point belongs to
grep -n "^def " src/xrdroot/roofit/cubature_batch.py
```

```mermaid
flowchart LR
    A["integration._cubature: one adaptive_integral per event"] --> B["cubature_batch.adaptive_integrals"]
    B --> C["one heap per event, unchanged stopping rules"]
    B --> D["func(groups, points): one call for all pending boxes"]
    D --> E["per-event arithmetic identical, fewer Python round trips"]
```

## What the wiring looks like, and what it bought so far

```python
def together(groups, points):
    values = np.empty(len(points))
    for group in np.unique(groups):
        chosen = groups == group
        values[chosen] = _integrand(inner, events[int(group)][1], rest)(points[chosen])
    return values
# then zip(events, adaptive_integrals(together, lows, highs, len(events), 0.0, epsRel, max_pts=…, size=len(rest)))
```

The single-event path is unchanged (`createIntegral` on rs401d's 2-D generic pdf still returns `12.80116083`), but **rs401d still times out at 300 s** with the batch in place. The reason is in the wiring: a fit asks most of its integrals **one event at a time**, so `len(events) > 1` rarely holds and the branch is bypassed.

## What that implies for the next attempt

Count how many calls actually reach the multi-event branch before optimising it further; if that number is small, the remaining ~10× against ROOT is in the per-box Python bookkeeping (`cubature._sums`, `_estimates`, `rule_points`, ~14 µs against 1.4 µs), not in how events are grouped.
