---
title: "Replacing iminuit means reproducing iminuit._core's mutable objects, not its algorithm"
kind: "gotcha"
summary: "Swapping iminuit for a pure-Python Minuit needs iminuit._core's mutable state objects (.add/.fix/.trafo.index/.is_valid/covariance.nrow), not just the algorithm — 15 of 35 fit tests fail without them."
tags: [iminuit, pyminuit, minuit2, fit, coverage-scope, object-model]
created: "2026-11-29T21:37:42.703Z"
updated: "2026-11-29T21:37:42.703Z"
---
Replacing the `iminuit` wheel with a pure-Python Minuit is blocked by an **object model**, not by an algorithm. `xrdroot`'s two Minuit surfaces are written against `iminuit._core`'s mutable *binding* objects, and a replacement that offers Minuit2's own `Add`/`Fix`/`Par` shapes fails 15 of the 35 tests in `tests/test_fit_root.py`, `tests/test_fit_graphs.py` and `tests/test_pyroot_minuit2.py` with `AttributeError: 'MnUserParameterState' object has no attribute 'add'`.

```text
  fit/minuit.py:42   iminuit()  -> import iminuit          (the Minuit facade)
  fit/minuit.py:55   core()     -> import iminuit._core    (the classes)
        |
        +-- pyroot/minuit2.py wraps core() and calls, on a STATE object:
              .add(name, value[, error[, low, high]])   :198, :210
              .fix(index) / .release(index)             :212
              .trafo.index(name)                        :206  (name -> number)
              .is_valid  .has_covariance                :325, :329
              .covariance.nrow   /   covariance[i, j]   :331-333
        +-- fit/minuit.py:275   from iminuit._core import MnContours
              and reads its answer as a 3-tuple, points at [2]
```

## What a drop-in replacement must reproduce

Exactly those seven shapes, on `MnUserParameterState`, plus `MnContours(...)(x, y, n)` answering a tuple whose `[2]` is the point list, and `MnPrint.global_level`. Anything less surfaces as an `AttributeError` inside `pyroot/minuit2.py`, not as a number that differs — which is why the swap looks close until the fit suite runs.

## The one measurement that decides it

```
pytest -q tests/test_fit_root.py tests/test_fit_graphs.py tests/test_pyroot_minuit2.py
```
With the wheel: **35 passed**. With `pyminuit` wired in (`iminuit()` returning `pyminuit`, `core()` returning `pyminuit.core`): **15 failed, 20 passed**. So the change is measurable in two seconds and must not be pushed before it is 35.

## A top-level package sits outside the coverage gate

`[tool.coverage.run] include = ["*/xrdroot/*"]`, so a package at `src/pyminuit/` — like the existing `src/pyminuit2/` — is **not** measured by `--cov=xrdroot`; a new one does not need 100 % coverage to pass the gate. `ruff check src tests tools`, `mypy` and `tools/maintainability.py check` **do** see it: three functions in the first draft were over the limits (`_inverse` npath 544, `Fumili.migrad` ccn 14 / cognitive 29 / npath 4098, `Minuit._absorb` cognitive 16) and were split, not excused.

## Minuit 1's own BFGS stalls where Minuit 2 does not

Written from scratch, a variable-metric minimiser with Minuit's parabolic line search reaches a parabola's minimum exactly (`(2, -1)`, f = 0, cov = 1) and **stops short on a Rosenbrock valley** (`(−1.11, 1.23)`, f = 4.45) where Minuit 2 reaches `(1.0000, 1.0000)`. `src/pyminuit/minuit1.py` therefore keeps Minuit 1's *interface* (its codes, commands and limit transformations) and delegates the descent to the engine that is pinned to ROOT's compiled Minuit2 — and says so in its docstring.
