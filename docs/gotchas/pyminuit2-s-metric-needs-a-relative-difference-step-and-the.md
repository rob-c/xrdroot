---
title: "pyminuit2's metric needs a relative difference step, and the error-squared seed breaks 27 tests"
kind: "gotcha"
summary: "Seeding pyminuit2's metric needs a difference step relative to each parameter's value; a fixed 1e-4 is rounding at 600, and seeding from error**2 instead breaks 27 of 81 tests."
tags: [pyminuit2, minuit, metric, hessian, finite-difference]
created: "2026-11-29T22:53:24.832Z"
updated: "2026-11-29T22:53:24.832Z"
---
`MnMigrad` seeds its inverse metric from the **diagonal of the Hessian** by central differences, and the difference step must be **relative to each parameter's value**: `step = 1e-4 * max(1.0, abs(values[index]))` in `src/pyminuit2/__init__.py::_seeded`. A fixed absolute `1e-4` is not a curvature measurement once a parameter is of order 600 — it is rounding — and the fit then stalls inside its own starting point.

```text
  fixed 1e-4        Gaussian fit, mean starts 0.43 -> settles 0.5066   (test_fit_root.py:142)
  relative 1e-4     same fit                        -> settles 0.43..0.4
  errors only       seeding from error**2 instead   -> 27 of 81 tests fail
```

## Why the step has to move with the value

A second difference is `(f(+h) - 2f(0) + f(-h)) / h²`. A binned chi-square is of order `1e4`; over `h = 1e-4` on an amplitude of 600 the numerator is a few ulps and the quotient is noise. The metric then holds `1 / max(|noise|, 1e-12)`, either absurdly large or clamped, and the line search spends its halvings without ever descending — the parameter never leaves its start.

## The seed that looks right and is not

Seeding the metric with each parameter's own step squared (`error**2`, Minuit's scaled coordinates) is the textbook temptation and it **breaks 27 of 81 tests**, because the surrounding `_bfgs`, `_search` and `_polished` all work in raw parameter units. If that seed is ever wanted, the whole descent must move into scaled coordinates at the same time — half a coordinate change is worse than none.

## How to check any change here

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyminuit.py tests/test_pyminuit2_oracle.py tests/test_pyroot_minuit2.py \
    tests/test_fit_root.py tests/test_fit_graphs.py
```

81 passed is the bar. `tests/test_pyminuit2_oracle.py::test_the_line_covariance_is_minuit2_s_unscaled_one` catches a step that is too coarse to `1e-10`, so it pins both ends of the choice.
