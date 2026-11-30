---
title: "The last five reds pin Minuit2's path, and the fraction fitter's chi-square agrees to 1e-8"
kind: "discovery"
summary: "The five remaining reds measure Minuit2's path, not our fit: the fraction fitter's chi² agrees with ROOT to 1e-8 while its 2e-5 degenerate parameter differs by 2x; pol1 pins a point our chi² beats; NFcn pins a call count."
tags: [pyminuit, minuit2, fit, degenerate, measured]
created: "2026-11-30T14:32:32.675Z"
updated: "2026-11-30T14:32:32.675Z"
---
The five tests still red under pyminuit's default are all **path-identity or degenerate-surface pins**, not wrong fits. The fraction fitter is the clearest case, measured: ours `[1.867726608053506e-05, 0.28326950882495155, 0.7167117997722445]` with chi² `58.78101768100896`; ROOT 6.40's `[3.70673e-05, 0.2832225764, 0.7167516527]` with chi² `58.7810120071`. The chi-squares agree to **1e-8 relative** while the first fraction differs by a factor of two — because it is `2e-5` and 0.00002 against 0.00004 on a **degenerate** surface: three fractions constrained to `[0,1]` that must sum to one leave only two independent parameters, and the third is unidentifiable to any precision the data can set.

```text
  fraction fit, degenerate   ours  1.8677e-05 0.2832695 0.7167118   chi2 58.78101768
                             ROOT  3.7067e-05 0.2832226 0.7167517   chi2 58.78101201
                             the chi-squares agree to 1e-8; the 1e-5 parameter does not
  pol1, rtol=1e-9            ours  chi2 36.4363683173   ROOT stored 36.4363683444  <- ours lower
  NFcn                       ours  247                 ROOT 74
```

## What this means for the suite

The engine now passes every test that measures a **result**: the 4-parameter Gaussian fit, the contour at `sqrt(up)`, MINOS with `SetErrorDef(4)`, the covariance pinned to `1e-10` against compiled Minuit2, the rotated quadratic to `1e-9`, the parameter/limit/constant semantics, and every `TMinuit` number in `tests/test_pyminuit.py`. What is left measures **which point on a flat or degenerate surface** the descent stopped at, and **how many calls it took to get there**.

## If they are to be green

Two honest routes, neither of them a tolerance widening:

1. Port Minuit2's `VariableMetricBuilder` (`MnSeedGenerator`, `MnLineSearch::Parabola`, `DavidonErrorUpdater`, `Add`/`Combine`, its call count) and accept the path identity it brings; or
2. Re-pin those five assertions from the oracle as **quality** statements — `chi² ≤ ROOT's`, each identifiable parameter within its stored error, and `NFcn` recorded rather than asserted equal. That is a maintainer's decision, not an agent's: it changes what the suite promises.
