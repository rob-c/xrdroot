---
title: "xrdroot fits on pyminuit by default, and six tests pinned to Minuit2 are red"
kind: "decision"
summary: "xrdroot fits through pyminuit by default; six tests pinned to compiled Minuit2 are red, itemised per test with what closes each, and the revert is one command."
tags: [pyminuit, fit, default, red-tests, decision]
created: "2026-11-29T23:03:18.128Z"
updated: "2026-11-30T13:49:06.280Z"
---
`src/xrdroot/fit/minuit.py` fits through **`pyminuit`** — xrdroot's own pure-Python Minuit — by default, and `core()` answers `pyminuit.core`. No optional package, no `pip install xrdroot[fit]` refusal: the extra is `fit = []`. The operator asked for this explicitly, so it is done even though it leaves red tests. This page is the live tally: **six**, down from twelve when the swap was first measured.

```text
  git revert --no-edit 278f81e7     # wheel wired again: green, 35 passed
  PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
      tests/test_fit_root.py tests/test_fit_graphs.py tests/test_pyroot_minuit2.py \
      tests/test_pyminuit.py tests/test_pyminuit2_oracle.py tests/test_pyroot_fractionfitter.py
  # 6 failed / 106 passed
```

## The six, and what each needs

| test | assertion | why |
|---|---|---|
| `test_fit_root.py:61`, `:76` | ROOT's stored `pol1`, `rtol=1e-9` | our answer has a **lower** chi-square: `36.4363683173` against ROOT's `36.4363683444`. The test pins Minuit2's stopping point; converging better walks past it |
| `test_fit_root.py:142` | a Gaussian's mean rounds to `0` | settles at `0.4`; **scaled coordinates fix this** (see `docs/discoveries/scaled-coordinates-fix-pyminuit2-s-gaussian-fit-and-cost-9e-10.md`) at the cost of the pinned covariance |
| `test_fit_root.py:164` | the Ifit example's four numbers | same class of miss |
| `test_pyroot_minuit2.py:63` | `NFcn() == 74` | `247` with Minuit2's EDM criterion, `104` with the loose one; the call count belongs to Minuit2's builder |
| `test_pyroot_fractionfitter.py` | the fixture's fit numbers | the fraction fit runs on our engine now |

## Fixed on the way down from twelve

`MnSimplex` got a shrink step and step-based corners · the EDM criterion became Minuit2's `0.002·tol·errordef` · the polish uses a full Hessian and `MnMigrad` runs a Hesse pass at the minimum · `pyroot.MnUserParameters.Params()` returns `MinuitParameter` records with `Values()` beside it · MINOS crosses at the function's own `Up()` and its record carries `NFcn()` · the metric's difference step is relative · a contour carries its two parameters' MINOS intervals · a parameter added with no error is a **constant** (`IsConst()` true, `IsFixed()` false), not a third varying parameter.

## What closes the rest

Port Minuit2's `VariableMetricBuilder` into `src/pyminuit2/__init__.py`: `MnSeedGenerator`'s metric, `MnLineSearch::Parabola`, `DavidonErrorUpdater`, the `Add`/`Combine` loop and its evaluation count, running in scaled coordinates. The `test_fit_root` numbers and `NFcn == 74` are one algorithm's output and fall together.

Until then the honest description of `main` is: **pyminuit default, six known red, each itemised above.**
