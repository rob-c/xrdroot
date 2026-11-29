---
title: "A fit oracle must be recorded at a tolerance both sides can reach"
kind: "gotcha"
summary: "ROOT's TF1 stops at EDM 0.1, so a converged implementation looks 5e-2 wrong against it; record with SetDefaultTolerance(1e-12)+SetDefaultStrategy(2) and the gap drops to 1e-9."
tags: [minuit2, pyminuit2, oracle, tolerance, differential-testing, bfgs]
created: "2026-11-29T18:11:58.309Z"
updated: "2026-11-29T18:11:58.309Z"
---
Two implementations of the same minimiser only agree as far as both were allowed to converge. `TF1`/`TGraph` in ROOT stops at Minuit's default EDM of 0.1, so a converged Python fit compared against it looks 5e-2 wrong on a Gaussian when it is in fact right — and once ROOT is told to converge too, the same pair agrees to 1e-9. Record the oracle at the tightest setting both sides can reach, or the test measures ROOT's tolerance instead of the algorithm.

```text
ROOT TF1 at default settings        ROOT TF1 at tolerance 1e-12
  stops at EDM 0.1                    runs to EDM 1e-12
        |                                   |
        v                                   v
  a "5e-2 error" that is             the real difference:
  ROOT's tolerance, not the           1e-9 on the line, 1e-5 on the Gaussian
  algorithm's fault
```

```bash
# ~/.cache/pyminuit2_oracle_tight.py - record the oracle at 1e-12, strategy 2
import array, ROOT
ROOT.Math.MinimizerOptions.SetDefaultTolerance(1e-12)
ROOT.Math.MinimizerOptions.SetDefaultStrategy(2)
g = ROOT.TGraph(5, xs, ys); f = ROOT.TF1("f", "[0]+[1]*x", 0, 4)
g.Fit(f, "Q0N"); print(f.GetParameter(1), f.GetParError(1), f.GetChisquare())
```

## What the numbers became

| problem | difference before | difference after |
|---|---|---|
| line slope, 5 points | 7e-11 (already tight) | 3e-11 |
| Gaussian amplitude | 5e-2 (ROOT's EDM 0.1) | 1e-5 |
| exponential `a·exp(-b x)` | 1.3e-4 | 1.4e-8 |

Two changes on the Python side paid for the rest: the metric is seeded from the diagonal of the Hessian (`MnSeedGenerator`'s trick, without which two parameters on different scales step at different rates), and a bounded parameter is kept by clamping the start, projecting the gradient at an active bound, and clamping plus re-evaluating the final point — a value left over from the unclamped trial is what reports an `FVal` matching no parameter set.

## Why there is no second, standalone oracle yet

`git -C rootsrc sparse-checkout add math/minuit2` fetches the sources, but `cmake -S rootsrc/math/minuit2` then stops in `copy_standalone.cmake` asking for ~15 headers plus `RVersion.hxx` and `LICENSE` from `core/`, `math/{mathcore,fit,fumili}` and `graf3d/eve`; matching them by basename picks wrong files (`Math/Util.h` came from `TEveUtil.h`). Either a full ROOT checkout (`git sparse-checkout disable`) or ROOT's own `minuit2_standalone` export is needed — until then ROOT's Minuit2 through `TF1` is the verifier.
