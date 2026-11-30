---
title: "The squeezed seed is slower, and the NaN log is RooFit's value cache"
kind: "discovery"
summary: "Measured to ground: the squeezed-covariance MINOS seed makes our engine slower (119 vs 112 calls - do not retry it); the NaN-log 9-vs-8 is RooFit's per-server value cache; TH1::Fit is 1.30 ms with 248 errstate pairs as the next cheap lever."
tags: [minuit2, minos, performance, roofit, fits, profile]
created: "2026-11-30T23:29:23.094Z"
updated: "2026-11-30T23:29:23.094Z"
---
Two follow-ups to the MINOS port were tried or measured to ground, and both belong in the record before anyone spends turns on them: **the squeezed-covariance seed makes our engine slower, not faster** (119 calls vs 112 on RooFit's Gaussian — the carried inverse Hessian over-trusts a curvature measured at a different point, and the port's Davidon update iterates more where a fresh diagonal is already right), and **the NaN-log count difference is RooFit's per-server value cache, not a missing engine cache**.

```bash
# the seed experiment, measured per probe before reverting (values stayed exact):
# with the squeezed seed: probes [6,6,6,6,7,16,7,9,7,7] = 72, total 119
# without (committed):    probes [6,6,6,6,6,11,7,8,6,6] = 68, total 112
# oracle: 108 (roots(105, abs=4)); intervals exact to six digits either way
```

```mermaid
flowchart TD
    A["carried InvHessian seed, dcovar=0"] --> B["probe descends from a trusted wrong metric"]
    B --> C["119 calls: the hard probe 11 -> 16"]
    D["fresh two-point diagonal, dcovar=1"] --> E["112 calls, values identical"]
    F["NaN log 9 vs 8: RooFit's per-server value cache"] --> G["unchanged point re-reads the cached NaN, no server logs"]
    H["TH1::Fit 1.30 ms = 0.9 FCN + 0.4 engine"] --> I["248 seterr/geterr pairs per fit = next lever"]
```

## Why the C++'s advantage does not transplant

`MnSeedGenerator.cxx:66-77` seeds from the state's `IntCovariance()` — verified to be the **unscaled InvHessian** (`MnUserParameterState.cxx:148-151`: only the external covariance gets `Scale(2*up)`) with `Dcovar = 0`. Our port's `_seed` measures a fresh two-point gradient and builds a diagonal metric with `Dcovar = 1`, and on this engine the fresh diagonal wins: the carried metric is measured at the minimum, but the probe starts at the kicked point where the curvature differs, and the first Davidon update from a "trusted" wrong metric (`dcovar = 0`) walks worse than from an admitted guess. The remaining 4-call gap to the oracle window has a different source — not the seed.

## The NaN log: ROOT's empty sixth line

`MnFcn.cxx` has **no value cache** (every call evaluates; `MnFcnCaller` caches only the transformed parameters), and `RooAbsReal::logEvalError` / `printEvalErrors` do not dedup. ROOT's 8 NaN lines for 9 bad points come from RooFit's per-server **value cache**: a re-evaluation at an unchanged point re-reads the cached NaN and no server calls `logEvalError`, so that call's log is empty — the test's "sixth bad point's log is empty". Ours evaluates fresh every call and logs 9. Making the sixth empty means RooFit's dirty-flag value cache, not a logging change.

## TH1::Fit's profile, for the per-call session

Unprofiled, one `gaus` fit on 10k events in 100 bins is **1.30 ms**: ~0.9 ms of FCN (61 calls × ~15 µs — the formula-tree evaluation, `parameters` mapping, `_capped`) plus ~0.4 ms of engine. The one cheap lever measured inside it: **248 `np.seterr`/`geterr` pairs per fit** (four per FCN call, from the `np.errstate` guards in `cost.chi2` and the model's raw evaluation) ≈ 0.2-0.4 ms. Hoisting them — one `errstate` around the minimisation in `fit/minuit.py`, the inner guards made conditional on an ambient-suppressed flag — is the design; both branches are already exercised by the suite (fits with the flag set, standalone cost evaluations without). ROOT's 55 calls at ~5 µs are the whole remaining gap after that.
