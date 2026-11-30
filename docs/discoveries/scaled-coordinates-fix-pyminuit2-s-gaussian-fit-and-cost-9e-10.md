---
title: "Scaled coordinates fix pyminuit2's Gaussian fit and cost 9e-10 on the pinned covariance"
kind: "discovery"
summary: "MnMigrad in scaled coordinates (u = x/step) makes the 4-parameter Gaussian fit converge instead of stalling at mean 0.4, but costs the pinned covariance test 9e-10; the VMC port would satisfy both."
tags: [pyminuit2, minuit, scaled-coordinates, gaussian-fit, measured]
created: "2026-11-30T10:21:25.579Z"
updated: "2026-11-30T10:21:25.579Z"
---
Giving `MnMigrad` **scaled coordinates** — the descent running in `u = x / step` for each free parameter, as Minuit does — fixed a genuinely broken fit outright: `tests/test_fit_root.py::test_pyroots_fit_of_a_python_gaussian_finds_its_mean_and_width` went from a mean of **0.4** to passing (mean rounds to 0), on a 200 000-entry histogram with a 4-parameter Gaussian. It also cost one pinned precision test, so the change is recorded rather than kept.

```text
  raw units          mean 0.4        test red
  u = x / error      mean ~0.0       test GREEN
  same change        tests/test_pyminuit2_oracle.py::...line_covariance_is_..._unscaled_one
                     error 0.09999999908119049 vs 0.1 ± 1e-10   RED
```

## The shape that works

A `_Scaled` wrapper around `_Problem` is enough: `value(u) = problem.value(u * step)`, `gradient(u) = problem.gradient(u * step) * step`, and limits divided by the step so `_clamped` and `_projected` keep working. The metric, the line search, the BFGS update and the EDM all then run in units where every parameter is of order one. Without it the first direction is wrong by five orders of magnitude in the amplitude and right in the mean, the line search finds nothing, and the fit dies inside its starting point.

## Why it was not kept

The pinned record `test_the_line_covariance_is_minuit2_s_unscaled_one` wants the error to `1e-10`; the scaled descent lands 9e-10 away, and 24 Newton polish steps instead of 8 did not tighten it. So this shape trades one red for one red. Before adopting it, take the covariance from `MnHesse` (already computed in raw units) and check whether the *point* or the *error* moved — the error is `sqrt(2·up·H^-1)`, so a point 1e-8 off shifts the second difference.

## What to do with this

Keep the two facts together: **the Gaussian fit needs scaled coordinates**, and **the pinned covariance needs the polish to reach Minuit2's last digits**. Both are inside the same function, so a port of Minuit2's `VariableMetricBuilder` — which is already in scaled coordinates with its own metric and line search — satisfies them together and is the only shape that satisfies both.
