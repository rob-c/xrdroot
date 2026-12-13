---
title: "TFumili runs on pyfumili, and the tutorial fitters are in the tree"
kind: "architecture"
summary: "TFumili/TFumiliMinimizer run on the pure-Python pyfumili (lazily imported), and TBinomialEfficiencyFitter, TMultiDimFit, TFractionFitFCN, TFitPanel, TFitEditor resolve as ROOT names; check with backends.installed() and the coverage command."
tags: [fumili, pyfumili, fitting, tutorials, backends, coverage]
created: "2026-11-30T08:07:13.610Z"
updated: "2026-11-30T08:07:13.610Z"
---
ROOT's Fumili family and the four fitters the tutorials still name are all in the tree as of `origin/main` `17954bac`, and none of them loads a compiled extension. `pyfumili` is a pure-Python Gauss-Newton minimiser; `TFumili` and `TFumiliMinimizer` drive it; `TBinomialEfficiencyFitter`, `TMultiDimFit`, `TFractionFitFCN`, `TFitPanel` and `TFitEditor` live beside them and resolve as `ROOT.<Name>`.

```mermaid
flowchart LR
  A["ROOT.TFumili<br/>pyroot/core/fumili.py"] -->|"_engine() at fit time"| B["backends.require('fumili')"]
  B --> C["pyfumili.minimize<br/>_plan / _descended / _covariance"]
  A --> D["TFumiliMinimizer"]
  E["pyroot/core/multidimfit.py<br/>TMultiDimFit,<br/>pyroot/core/fitters_extra.py<br/>TFractionFitFCN, TFitPanel, TFitEditor"] -.->|"name in core FAMILIES"| A
```

## What each piece answers

- `src/pyfumili/__init__.py` — `minimize(fcn, start, *, errors, limits, fixed, up) -> FumiliResult`. Newton steps on a numerically measured Hessian, damped until the function descends; `covariance = 2 * up * H^-1`, fixed parameters keep a zero row and column. The body is split into `_plan`, `_descended` and `_covariance` because the maintainability gate counts NPath (it was 3456 against a limit of 200).
- `src/xrdroot/pyroot/core/fumili.py` — `TFumili` (`SetFCN`, `SetParameter`, `SetParLimits`, `FixParameter`, `SetErrorDef`, `Minimize`/`Fit`, `GetParameter`, `GetParError`, `GetErrors`, `GetCovarianceMatrix(Element)`, `Chisquare`, `GetNumberTotal/FreeParameters`, `GetMinimizationMethod`) and `TFumiliMinimizer` (`MinimizerType()`/`Algorithm()` → `"Fumili"`). `pyfumili` is imported **inside** `_engine()`, because it is an optional dependency and an eager import fails the contract as `[optional-eager]`.
- `src/xrdroot/pyroot/core/binomialfit.py` — `TBinomialEfficiencyFitter` (`Set`, `SetPrecision`, `Fit`, `GetFitter`, `EvaluateFCN`) over `pyfit.fit.binomial`, by the binomial likelihood and with ROOT's options `I`, `R`, `Q` and `S`.
- `src/xrdroot/pyroot/core/multidimfit.py` — `TMultiDimFit` over `pyfit.multidim`, which chooses the terms by ROOT's search; `multidimprint.py`, `multidimcode.py` and `multidimhists.py` are what it prints, writes and books.
- `src/xrdroot/pyroot/core/fitters_extra.py` — `TFractionFitFCN` (`SetData`, `SetMC`, `SetParameters`, `__call__`), and `TFitPanel`/`TFitEditor` as recorded widgets: `Show`/`Hide`/`SetOptions` and `PerformFit` nothing drawn, which is the project's rule for a click-only widget.

## Registering another one

A module in `pyroot/core/` reaches `ROOT.<Name>` only when its bare name is in the `FAMILIES` tuple of `src/xrdroot/pyroot/core/__init__.py`; `_gather()` imports each and copies `__all__`. And a fitting family belongs in `xrdroot/fit/backends.py`'s `FAMILIES` once its module exists — that table now reads `("minuit2", "fumili")`.

## How to check it

```bash
PYTHONPATH=src python -c "from xrdroot.fit import backends; print(backends.installed(), backends.missing())"
# ('minuit2', 'fumili') ()
PYTHONPATH=src python -c "
import xrdroot.pyroot as P
f = P.TFumili(); f.SetParameter(0, 'a', 0.0, 0.1); f.SetFCN(lambda p: float((p[0]-2.0)**2))
print(f.Minimize(), f.GetParameter(0), f.GetParError(0))"          # 0 2.0 1.0
PYTHONPATH=src python -m pytest -q --cov=pyfumili --cov=xrdroot.pyroot.core.fumili \
    --cov=xrdroot.pyroot.core.fitters_extra tests/test_pyfumili_and_fitters.py   # 25 passed, 296 stmts at 100 %
```
