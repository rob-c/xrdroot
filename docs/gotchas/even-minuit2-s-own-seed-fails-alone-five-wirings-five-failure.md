---
title: "Even Minuit2's own seed fails alone: five wirings, five failure sets, no shrinkage"
kind: "gotcha"
summary: "Wiring Minuit2's own 2*up*step**2 seed into MnMigrad alone gives NFcn 339 and re-reds the Gaussian — the fifth single-piece failure, so the descent must be replaced wholesale."
tags: [pyminuit2, minuit2, seed-metric, measured, port]
created: "2026-11-30T16:57:35.425Z"
updated: "2026-11-30T16:57:35.425Z"
---
Minuit2's own seed metric — `2 * up * step**2` from `MnSeedGenerator`, the correct formula, landed as `builder.seed_metric` — was wired into `MnMigrad` alone and measured: **`NFcn` 339** (was 247), the Gaussian fit red again, and a bound test red. Reverted. That is the fifth single-piece wiring measured this session, and the set of failures changed shape without shrinking.

```text
  baseline                                      5 failed / 116 passed   NFcn 247
  seed = 2*up*step**2 (Minuit2's own)           7 failed   NFcn 339    (this attempt, reverted)
  seed = step**2 without the up                 27 of 81 red            (earlier, reverted)
  cheap gradient, 2 evals/coordinate            NFcn 199, Gaussian + covariance red
  scaled coordinates u = x/step                 Gaussian green, covariance + contour red
  MnPosDef after every update                   Rosenbrock + a triple-Gaussian red
```

## Why even the right seed fails alone

The seed metric is not a free parameter: it fixes the *scale of the first step*, and Minuit2's line search, gradient calculator and EDM criterion are all tuned to that scale. Ours are tuned to a finite-difference inverse Hessian, whose first step is a different size entirely. Put Minuit2's seed in front of our line search and the search starts too far out, halves repeatedly (339 calls), and on a Gaussian still stalls.

## The measurement that settles it

Five attempts, five different failure sets, none smaller. The seed, the gradient calculator, the line search, the update and the repair are **one algorithm with one tuning**; transplanting any piece without the rest changes the tuning of everything it touches. So the remaining work is exactly one shape: replace `MnMigrad`'s descent wholesale with a driver over `builder.py`'s four functions *plus* a Minuit2-shaped line search and gradient calculator, in one commit, accepted only when `NFcn == 74` and the two `pol1` fits and Ifit and the fraction fitter all pass together.

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyminuit.py tests/test_pyminuit2_oracle.py tests/test_pyminuit2_builder.py \
    tests/test_pyroot_minuit2.py tests/test_fit_root.py tests/test_fit_graphs.py \
    tests/test_pyroot_fractionfitter.py
# 5 failed / 116 passed is the baseline; a change in the failure *set* is a trade, not a gain.
```
