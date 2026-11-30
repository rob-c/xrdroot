---
title: "MINOS walks Minuit2's crossing search, not a cold bisection"
kind: "discovery"
summary: "MINOS ported from MnFunctionCross: 5065 calls to 68, intervals matching the oracle to six digits; MnHesse/MnMinos must answer both C++ overloads - bare state and minimum - which the oracle pins proved."
tags: [minuit2, minos, roofit, fits, performance, port]
created: "2026-11-30T22:48:35.690Z"
updated: "2026-11-30T22:48:35.690Z"
---
MINOS is a port of Minuit2's crossing search now (`92c530c9`): **5065 calls to 68 on RooFit's Gaussian, the intervals matching the oracle to six digits**, and the walk is the C++'s own structure — the covariance kick, the warm probes, the line-then-parabola prediction. The port also surfaced a structural lesson: **Minuit2's `MnHesse` and `MnMinos` are overloaded on what they are handed, and xrdroot's single entry point must answer both shapes.**

```bash
# the per-phase oracle probe, same fit both kits
mini.migrad(); mini.hesse(); mini.minos()
# ORACLE: 32 / 42 / 108, errors 0.2642917 0.1865368
# ORACLE merrors: m (-0.265654, +0.266688), s (-0.169940, +0.206913)
# xrdroot now:    32 / 42 / 112, merrors identical to six digits
```

```mermaid
flowchart TD
    A["MnMinos before: cold MnMigrad per probe, 1e-10 tolerance, bisection"] --> B["5065 calls"]
    C["MnFunctionCross port: kick along covariance line, warm probes at 0.5*eps"] --> D["68 calls, values exact"]
    E["MnHesse(fcn, bare state) - C++ measures a gradient first"] --> F["oracle pins the bare answer"]
    G["MnHesse(fcn, FunctionMinimum) - C++ reuses the gradient"] --> H["RooFit 42 = oracle"]
    F --> I["one entry, two shapes: FunctionMinimum._internal carries the warmth"]
    H --> I
```

## The two-overload lesson

`MnUserParameterState` must stay bare — it has no gradient in the C++, so `MnHesse(line, minimum.UserState())` measures one, and the standalone-oracle pins (`test_the_line_covariance_is_minuit2_s_unscaled_one` and friends, 3.5e-7 off when the state went warm) are the C++'s bare answer. The warmth lives on `FunctionMinimum._internal`, and `Found._src` (set in core's `_found`) carries the minimum through the iminuit-shaped facade, so `pyminuit.hesse`/`minos` hand the Found and a direct `MnHesse(fcn, state)` call stays bare. **When porting an overloaded C++ entry point, port the overloads, not one path with a flag.**

## What the walk is, for the next session

`MnFunctionCross.cxx` (554 lines) in full: the aim is `amin + up`; probes are `MnMigrad` at the strategy's *next lower* level and tolerance `0.5·eps`, started from the previous probe's found values (`_probe` writes them back); the first two points come from `aopt = sqrt(up/(f0−amin)) − 1` clamped to [−0.5, 1]; `L300` steps outward by fifths until the slope rises; `L460` predicts linearly; three points fit a parabola (`L500`) whose positive-slope root is the crossing, with the window/ileft/iright clamps. A slope that does not rise steps outward rather than dividing by it — that guard is what `test_minimize_is_minuit_on_any_function_with_limits_and_fixed_parameters` pins, and it costs two calls on the RooFit problem.

## Remaining gaps, measured

- The counts test wants `roots(105, abs=4)`; we sit at 112 (68 for MINOS vs 66). The named mechanism: the C++ probe seeds from the minimum's **squeezed covariance** (`MnCovarianceSqueeze::Down` when the scanned parameter is fixed) — ours re-measures a diagonal; the 11- and 8-call probes (of [6,6,6,6,6,11,7,8,6,6]) are where it pays. Seeding the probes with the squeezed covariance is the next lever, measured per probe.
- The NaN-log count (9 vs 8) remains, mechanism to check: whether `MnFcn` caches the last evaluated point.
