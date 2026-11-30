---
title: "Scaled coordinates cannot ship alone: they move the covariance and the contour with them"
kind: "discovery"
summary: "Scaled coordinates fix the Gaussian fit but break the covariance and contour pins (measured twice: 6/106 then 7/105), because the polish and Hesse read raw second differences; ship the whole VariableMetricBuilder instead."
tags: [pyminuit2, minuit, scaled-coordinates, covariance, measured]
created: "2026-11-30T14:28:04.374Z"
updated: "2026-11-30T14:28:04.374Z"
---
Scaling `MnMigrad`'s descent into `u = x / step` cannot be shipped on its own. It was built twice in one session and measured twice: **6 failed / 106 passed** the first time, **7 failed / 105 passed** the second (the contour pin broke too, once the Hesse chain was involved). Both times the Gaussian fit went green and the covariance/contour pins went red, and both times the change was reverted unshipped.

```text
  raw coordinates     6 failed / 106 passed   Gaussian mean 0.4   covariance at 1e-10 GREEN
  u = x / step (1st)  6 failed / 106 passed   Gaussian GREEN      covariance 9e-10 RED
  u = x / step (2nd)  7 failed / 105 passed   Gaussian GREEN      covariance + contour RED
```

## Why the coordinates cannot travel alone

`_polished`, `MnHesse` and `MnContours` all read **second differences in the parameters' own units**. Move the descent into scaled coordinates and the final point shifts by about `1e-8`; a second difference taken there is a different number in its tenth digit, so the error becomes `0.09999999908119049` where the record pins `0.1 ± 1e-10`, and a contour drawn at `sqrt(up)` radii inherits the same shift. Nothing in the fit is wrong — the *measurement of the curvature* moved.

## What to ship instead

Minuit2's `VariableMetricBuilder` whole, in `src/pyminuit2/__init__.py`: `MnSeedGenerator`'s metric, `MnLineSearch::Parabola`, `DavidonErrorUpdater`, the `Add`/`Combine` loop and its evaluation count — all of them in scaled coordinates and all of them feeding one covariance. Then the Gaussian fit, the covariance, the contour, `NFcn == 74` and the `test_fit_root` pol1 numbers move together, which is what the six remaining reds are waiting for.

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyminuit2_oracle.py tests/test_pyminuit.py tests/test_pyroot_minuit2.py \
    tests/test_fit_root.py tests/test_fit_graphs.py tests/test_pyroot_fractionfitter.py
# 6 failed / 106 passed is the state to beat; the number to watch is the covariance's tenth digit
```
