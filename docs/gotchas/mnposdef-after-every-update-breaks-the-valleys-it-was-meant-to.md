---
title: "MnPosDef after every update breaks the valleys it was meant to protect"
kind: "gotcha"
summary: "Making the metric diagonally dominant after every Davidon update breaks Rosenbrock and a triple-Gaussian stress fit — the fourth Minuit2 piece measured to fail alone; the builder must be ported whole."
tags: [pyminuit2, minuit2, metric, posdef, measured]
created: "2026-11-30T16:51:43.125Z"
updated: "2026-11-30T16:51:43.125Z"
---
Repairing the metric with `MnPosDef`'s rule **after every** Davidon update costs more than it buys: Rosenbrock and a triple-Gaussian stress fit both break. Measured, then reverted. It is the fourth half-wiring of Minuit2 into `src/pyminuit2/__init__.py` that a single piece cannot carry.

```text
  baseline                                   5 failed / 116 passed
  nearest_positive_definite after every _bfgs  Rosenbrock RED, stress triple-gaussian RED   (reverted)
  metric seeded from error**2                 27 of 81 RED                                 (reverted)
  cheap gradient (2 evals/coord)              NFcn 199, Gaussian + covariance RED          (reverted)
  scaled coordinates (u = x/step)             Gaussian GREEN, covariance + contour RED     (reverted)
```

## Why the repair hurts

`nearest_positive_definite` makes the matrix diagonally dominant by lifting each diagonal above its row's off-diagonal weight. On a genuine valley — Rosenbrock's long curved floor, a triple Gaussian's overlapping widths — the true inverse Hessian is *legitimately* ill-conditioned with large off-diagonals, so the lift inflates exactly the direction the search needs to travel along. Minuit2 tolerates that because its builder recomputes and re-seeds the metric and its line search spends several points per direction; ours would have to change with it.

## The rule this leaves

A single piece of Minuit2's builder cannot be dropped into a different descent: **the metric seed, the line search, the update, the repair and the call accounting are one algorithm**. Each of the four attempts above names the piece that failed, so a fifth attempt should change at least two of them at once — or, better, replace the descent wholesale.

## How to check the next attempt

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyminuit.py tests/test_pyminuit2_oracle.py tests/test_pyminuit2_builder.py \
    tests/test_pyroot_minuit2.py tests/test_fit_root.py tests/test_fit_graphs.py \
    tests/test_pyroot_fractionfitter.py
# 5 failed / 116 passed is the state to beat; anything that changes the *set* of failures
# without shrinking it is a trade, not a gain.
```
