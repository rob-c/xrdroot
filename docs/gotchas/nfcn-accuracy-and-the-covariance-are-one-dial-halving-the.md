---
title: "NFcn, accuracy and the covariance are one dial: halving the gradient costs two tests"
kind: "gotcha"
summary: "Halving the gradient's evaluations takes NFcn from 247 to 199 (ROOT takes 74) and costs the Gaussian and covariance pins; accuracy, call count and covariance move together, so only the VariableMetricBuilder port fixes NFcn."
tags: [pyminuit2, minuit, nfcn, gradient, measured]
created: "2026-11-30T14:37:35.513Z"
updated: "2026-11-30T14:37:35.513Z"
---
`_Problem.gradient` in `src/pyminuit2/__init__.py` is **four evaluations per coordinate** (two central differences combined by Richardson), while Minuit2's `Numerical2PGradientCalculator` is two. Dropping the refinement for the descent halves the count — `NFcn` **247 → 199** on the 2-parameter parabola — and immediately costs the two tests that pin numerical accuracy: the 4-parameter Gaussian fit and `test_the_line_covariance_is_minuit2_s_unscaled_one`. Measured, then reverted.

```text
  refined gradient (4 evals/coord)   NFcn 247   Gaussian GREEN   covariance 1e-10 GREEN
  plain difference (2 evals/coord)   NFcn 199   Gaussian RED     covariance RED
  ROOT's Minuit2                     NFcn  74
```

## Why the count cannot be tuned

`NFcn` is a property of the *algorithm*, not of the arithmetic: Minuit2 takes one central difference per coordinate per gradient, seeds its metric once, and its variable-metric builder decides how many line-search points to spend — 74 for this parabola. Ours takes two differences per coordinate, re-seeds before a restart, and spends its own line-search points. Every knob that lowers the count (a cheaper gradient, a tighter EDM, no restart) also lowers accuracy somewhere the suite measures, and every knob that raises accuracy raises the count. The three measurements this session form one picture: **accuracy, count and the covariance are one dial**, which is exactly why Minuit2's `VariableMetricBuilder` has to be ported rather than approximated.

## What to do instead of tuning

Port the builder into `src/pyminuit2/__init__.py` — `MnSeedGenerator`'s metric, `MnLineSearch::Parabola`, `DavidonErrorUpdater`, the `Add`/`Combine` loop — and let its own call accounting answer `NFcn`. Then `tests/test_pyroot_minuit2.py::test_migrad_finds_the_minimum_in_the_calls_roots_minuit2_takes` is true by construction instead of by coincidence.

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyroot_minuit2.py -k calls_roots_minuit2_takes
```
