---
title: "GoFTest's branch boundary and tail behaviour are data, not bugs"
kind: "discovery"
summary: "GetSigmaN's 2000-observation branch is a real 3% step, and PValueADKSamples extrapolates to NaN without a clamp — port ROOT's data exactly and chase oracle disagreements to their root."
tags: [goftest, anderson-darling, oracle, porting]
created: "2026-12-01T09:16:21.507Z"
updated: "2026-12-01T09:16:21.507Z"
---
Porting a ROOT numeric function is not done until its *data* is reproduced bit-for-bit; two `GoFTest` details only surfaced because the oracle disagreed and the disagreement was chased to its root.

## What happens

`GoFTest::GetSigmaN` switches to Euler–Mascheroni and π²/6 for `N ≥ 2000`, and the switch is a genuine **3% step** in sigma — ROOT's own comment ("difference in g is ~5·10⁻³") is wrong. The exact branch's `g` is also *not* the full pair sum Σᵢ<ⱼ1/(ij)≈(H²−H₂)/2 — the outer factor is `invI[N-i]`, a restricted corner sum (~32 at N=2000, versus π²/6≈1.64 in the asymptotic branch), so a vectorised port must transcribe the loop, not derive from the paper.

`PValueADKSamples` extrapolates linearly in the logit with **no clamp**: far below the table the exponent overflows and ROOT's own answer is `nan` (C++ `inf/inf`), far above it the p-value sinks to ~8e-32 without reaching 0. A Python port that raises on `log(x≤0)` or returns 1.0 where ROOT gives nan is wrong.

## What to do

Use a NaN-safe log and let the statistic go NaN exactly as C++ does, and do not "smooth" the 2000-observation discontinuity in tests — assert each branch against its own oracle value. When the oracle disagrees with a faithful transcription, suspect the *data* first (bin-edge fp rounding put a `Fill(0.0)` in the lower bin), then the port. The tutorials harness prints p-values at `%f`, so integrator-level differences (ROOT's `IntegratorOneDim` vs our `TF1::Integral` engine, ~1e-8 relative) are invisible — verify against 15-figure oracle probes, then trust the tutorial comparison.

```mermaid
graph LR
    probe[oracle macro, %.15g] --> compare{bit-identical?}
    compare -- no --> trace[transcribe ROOT's loop literally in Python]
    trace --> branch{same as engine?}
    branch -- no --> fixengine[fix the engine port]
    fixengine --> compare
    branch -- yes --> data[data difference: bins or edges fp]
    data --> tutorial[run the tutorial itself]
```
