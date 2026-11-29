---
title: "Fitting twice drives Minuit2 to its fixed point - and buys three digits"
kind: "discovery"
summary: "ROOT's Minuit2 needs two Fit passes at tolerance 1e-16 to reach its fixed point; against that, pyminuit2 agrees to 1e-10 including a Gaussian's amplitude."
tags: [minuit2, pyminuit2, oracle, convergence, gaussian, newton]
created: "2026-11-29T18:33:05.404Z"
updated: "2026-11-29T18:33:05.404Z"
---
ROOT's Minuit2 stops when its EDM goal is met, so a *single* `Fit` call leaves a few times `1e-7` on a weakly curved parameter — a Gaussian's amplitude was the visible one. Fitting **twice** (the second call starting from the first answer) drives Minuit2 to its own fixed point, and `MinimizerOptions.SetDefaultTolerance(1e-16)` with `SetDefaultStrategy(2)` gets the rest: against that recording, pyminuit2 now agrees to `1e-10` everywhere, the amplitude included.

```text
one Fit pass at tolerance 1e-12        two Fit passes at tolerance 1e-16
  stops where EDM < goal                 second pass starts at that answer
  Gaussian amplitude 1.9956887419       Gaussian amplitude 1.9956882206
  |                                      |
  v                                      v
  pyminuit2 looks 2.6e-7 away            pyminuit2 is 2.0e-10 away
  (the gap was ROOT's stop)             (the gap is rounding)
```

```bash
# ~/.cache/pyminuit2_oracle_tight.py - the recording that makes 1e-10 comparison possible
ROOT.Math.MinimizerOptions.SetDefaultTolerance(1e-16)
ROOT.Math.MinimizerOptions.SetDefaultStrategy(2)
f = ROOT.TF1("h", "[0]*exp(-0.5*((x-[1])/[2])^2)", -2, 2)
g.Fit(f, "Q0N"); g.Fit(f, "Q0N")      # the second pass is the one that converges
```

| parameter | single pass | two passes, 1e-16 |
|---|---|---|
| Gaussian amplitude | 2.6e-7 from pyminuit2 | **2.0e-10** |
| Gaussian width | 1.5e-8 | **6.1e-11** |
| line intercept / slope | 2.3e-9 / 5e-10 | **7.8e-10 / 6.3e-10** |
| exponential a / b | 7.0e-9 / 8.2e-9 | **4.7e-10 / 1.8e-10** |

## What the Python side needed

One thing mattered: a **Newton step at the end** of `MnMigrad` (Hessian diagonal, inverted, accepted only if it lowers the function), which removes the `sqrt(tolerance/curvature)` residue the EDM test leaves behind. Richardson's two-step gradient helps a little but is not the limit — the limit is where the descent is allowed to stop. The `MnHesse` covariance and the `MnContours` axes sit at `1e-8`, the `h = 1e-4` second difference's own floor, not an algorithmic gap.
