---
title: "rs401d is one scalar integral per event, not a cache problem"
kind: "gotcha"
summary: "A memo makes rs401d 2× faster only by mixing scalar and array answers; the true cost is one 2-D adaptive integral per event at integration.py:445, ~14 µs per box against ROOT's 1.4 µs."
tags: [performance, roofit, integration, caching, rs401d]
created: "2026-11-29T13:43:11.410Z"
updated: "2026-11-29T13:43:11.410Z"
---
A memo on `RooRealIntegral.compute` does not make rs401d faster — it makes it *wrong*: the apparent 2× came from returning a cached array where a scalar was expected. The real shape of the cost is **one whole 2-D adaptive integral per event**, and a Python floor of ~14 µs per rule box that no cache can remove.

```bash
# the loop that decides everything (src/xrdroot/roofit/integration.py:445)
for index, c in events:
    found[index] = adaptive_integral(_integrand(inner, c, rest), lows, highs, 0.0, epsRel, …).value
# 141 rule boxes per integral, ~2 ms per integral after warm-up, ~20 000 integrals in one fit
```

```mermaid
flowchart LR
    A["fit: ~20 000 likelihood evaluations"] --> B["one 2-D integral per event"]
    B --> C["141 boxes each"]
    C --> D["14 us per box in Python"]
    D --> E["2 ms per integral, 125 s per fit"]
    F["a memo keyed on parameters"] --> G["hits only by returning an array for a scalar: invalid"]
```

## What the three measurements showed

| attempt | result |
|---|---|
| memo keyed on the function's leaf values | `fitTo` 125 s → **63.9 s**, tutorial 69.7 s vs ROOT's 64.0 s — then **FAIL**: `operands could not be broadcast together with shapes (693,) (101,)` |
| memo keyed on values **plus** the context's array shape | **no hits at all**, back to the 300 s timeout |
| where the calls come from | `integration.py:445`: a scalar integral **per event**, so the fit's 20 000 integrals are 20 000 different questions |

The second row is the proof: the fast run was returning a cached **array** where a **scalar** was expected. A cache cannot help a workload that asks a new question every time.

## The Python floor, and the only change that beats it

Each integral is ~141 boxes and ~2 ms, i.e. **~14 µs per box** — the integrand evaluation plus numpy bookkeeping (`rule_points`, `_sums`, `_estimates`) that C++ does in 1.4 µs. That is a floor of ~10× against ROOT for this algorithm, which is why rs401d cannot be cached into native speed.

The fix is to stop looping over events: **evaluate all events at the same rule points in one call** and accumulate per event with vectorised arithmetic, so the box count is paid once per parameter setting rather than once per event. That is a rewrite of `_cubature`'s event loop (and `_adaptive_events`), and it is where further rs401d work has to start.
