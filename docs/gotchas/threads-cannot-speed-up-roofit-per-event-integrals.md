---
title: "Threads cannot speed up RooFit's per-event integrals"
kind: "gotcha"
summary: "A thread pool over RooFit's per-event integrals leaves rs401d at 300 s against ROOT's 64 s because the per-box work is GIL-bound Python bookkeeping; only batching events into one integrand helps."
tags: [performance, roofit, integration, threads, gil, rs401d]
created: "2026-11-29T13:55:53.428Z"
updated: "2026-11-29T13:55:53.428Z"
---
Threads do not speed up RooFit's per-event integrals: the work inside each rule box is Python-level bookkeeping (`rule_points`, `_sums`, `_estimates` over ~30-element lists), which holds the GIL, so a thread pool over events buys nothing. Measured once on the real tutorial — 300.0 s against the oracle's 64.0 s, unchanged — and reverted rather than kept as an optimisation that optimises nothing.

```bash
# the shape that does not help (src/xrdroot/roofit/integration.py, `_cubature`)
with ThreadPoolExecutor(max_workers=min(8, len(events))) as pool:
    values = list(pool.map(one_event_integral, events))
python -m tools.tutorials run … --only roofit/roostats/rs401d_FeldmanCousins.py   # 300.0 s, unchanged
```

```mermaid
flowchart LR
    A["events: one integral each"] --> B{"spread over threads?"}
    B -->|"threads"| C["GIL: bookkeeping is Python - no throughput"]
    B -->|"processes"| D["integrand closures are not picklable"]
    B -->|"one batched integrand"| E["all events at the same rule points - the only win"]
```

## Why each kind of parallelism fails or works here

| approach | verdict |
|---|---|
| a thread pool over events | **no gain**: the per-box work is Python bookkeeping that holds the GIL, so the pool serialises. Processes would need the integrand closures to be picklable, which they are not without restructuring the call path |
| batching the events into one integrand | the win: `_integrand` already accepts an array of points, so the rule can be evaluated for every event in one NumPy call and accumulated per event, paying the ~141-box loop once per parameter setting instead of once per event |

## The numbers this rules against

A single 2-D integral is ~141 rule boxes and ~2 ms in xrdroot against ROOT's 0.2 ms — ~14 µs per box against 1.4 µs — and rs401d asks for roughly 62 000 of them per run. That gap is per-box Python overhead, so only fewer, bigger evaluations close it; adding workers to the same number of boxes cannot.
