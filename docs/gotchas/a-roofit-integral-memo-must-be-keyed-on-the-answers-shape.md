---
title: "A roofit integral memo must be keyed on the answer's shape"
kind: "gotcha"
summary: "Memoising RooRealIntegral on leaf values takes rs401d's fit from 125 s to 63.9 s (69.7 s vs ROOT's 64.0 s) but must be keyed per answer shape, or a cached array is handed to scalar code."
tags: [performance, roofit, integration, caching, rs401d]
created: "2026-11-29T13:35:38.029Z"
updated: "2026-11-29T13:35:38.029Z"
---
rs401d's 125 s fit is **recomputation**: `RooRealIntegral.compute` in `src/xrdroot/roofit/integral.py` recalculates on every call, and a fit asks for the same point repeatedly through its line search and numerical gradient. A memo on the function's leaf values took `fitTo` from **125 s to 63.9 s** and the whole tutorial from **>300 s to 69.7 s against ROOT's 64.0 s** — but it has to be keyed on the *answer's* shape, or a cached array comes back for a scalar query and the run dies on a broadcast.

```bash
# the 2-D generic-pdf integral, after warm-up
20 distinct parameter values   0.041 s      # ~2 ms each; my earlier 11.6 ms included compilation
20 repeated values             0.000 s      # what a memo buys, and what the fit is asking for
# end to end, with the leaf-value memo in place
python -m tools.tutorials run … --only roofit/roostats/rs401d_FeldmanCousins.py
#   xrdroot 69.7 s   oracle 64.0 s   FAIL: operands could not be broadcast together (693,) (101,)
```

```mermaid
flowchart LR
    A["fitTo"] --> B["RooRealIntegral.compute"]
    B --> C{"memo on leaf values?"}
    C -->|no| D["recompute: 125 s"]
    C -->|"yes, one cache"| E["63.9 s, then a wrong-shape answer: (693,) vs (101,)"]
    C -->|"yes, per answer shape"| F["the fix: 63.9 s and correct"]
```

## Why the shape is part of the answer

An integral called with a scalar context returns a number; the same integral called with a per-event context (arrays in `ctx`, built by `_events`/`_cubature`/`_adaptive_events` in `roofit/integration.py`) returns an array of that shape. Keying only on parameter values conflates the two, and the cache hands an array to code expecting a scalar. Keying on the *context's* shapes instead is too strict — every call differs, hits vanish, and the run is back to a 300 s timeout. The workable key is the parameter values **plus the shape of the result**, so scalar and per-event answers live in separate slots.

## What this leaves for the next attempt

Enumerate the integral contexts first (which are per-event, which scalar), then add a per-shape memo to `compute`; `_events`, `_cubature` and `_adaptive_events` are where array contexts are made. Verify with the 70 s tutorial run and the oracle comparison — a cached integral that shifts a printed limit is a regression, not a speedup. The measurement to beat is `fitTo` 125 s, and 63.9 s is already demonstrated.
