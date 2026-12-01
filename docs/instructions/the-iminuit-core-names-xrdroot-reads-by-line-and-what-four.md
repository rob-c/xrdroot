---
title: "The iminuit._core names xrdroot reads, by line, and what four attempts at the swap left"
kind: "instruction"
summary: "The exact iminuit._core names pyroot/minuit2.py reads with line numbers, the four measured attempts at replacing iminuit (15 to 12 failures), and the three engine-parity numbers that remain."
tags: [iminuit, pyminuit, fit, checklist, minuit2, parity]
created: "2026-11-29T22:09:07.511Z"
updated: "2026-11-29T22:09:07.511Z"
---
The fit swap is a **name-by-name checklist**, and four measured attempts this session took it from 15 failures to 12. Every name below was read from a real `AttributeError` in `pyroot/minuit2.py` or `fit/minuit.py` — not guessed — so a fresh attempt starts from this list instead of rediscovering it.

```text
  attempt                                  pytest -q tests/test_fit_root.py \
  -------------------------------------------------  tests/test_fit_graphs.py \
  1  swap iminuit()/core() -> pyminuit              tests/test_pyroot_minuit2.py
  2  + mutable state: .add .fix .trafo.index          15 failed / 20 passed
     .is_valid .has_covariance covariance.nrow
     cov[i,j] .Params() .Value() __getitem__ __iter__  15 / 20
  3  + FCN._nfcn, set_limits, has_lower_limit,        13 / 22
     covariance always a view, Found.state unwrap
  4  + has_lower_limit/has_upper_limit/lower_limit/   12 / 23   <- c2ebc318
     upper_limit as PROPERTIES, set_value,
     set_lower_limit, set_upper_limit, remove_limits,
     Found.has_covariance/_src, one _parameters_of
```

## The names `pyroot/minuit2.py` reads, and where

| line | reads |
|---|---|
| `:174`, `:180` | `MinuitParameter.has_lower_limit`, `.lower_limit` — **properties**, not calls |
| `:206` | `state.trafo.index(name)` |
| `:207`, `:209`, `:211` | `state.add(name, value[, error[, low, high]])` |
| `:215`, `:218` | `state.fix(i)`, `state.release(i)` |
| `:230` | `state.set_lower_limit(i, low)` (and `set_upper_limit`) |
| `:265` | `state.trafo.variable_parameters` |
| `:299`, `:305` | `MnUserParameterState(minimum.state)` — a minimum's record passed where a state is expected |
| `:318`, `:321`, `:324` | `state.is_valid`, `.has_covariance`, `.covariance` (`nrow`, `cov[i,j]`, **never None**) |
| `:393`, `:408` | `found.has_covariance` on the *minimum* record, beside `has_posdef_covar` |
| `:521` | `list(state.Params())` |
| `:616` | `core().MnMinos(fcn, minimum, strategy)` — the **minimum**, not the state |
| `:667` | `core().MnContours(fcn, minimum, strategy)` |
| `:275` | `from iminuit._core import MnContours` in `fit/minuit.py` |

## What is left is engine parity, not names

At attempt 4 the remaining 12 failures are numerical, and each names its own oracle problem: `MnScan` returns **2.6** where Minuit2 returns **3.0** and **1.80** where it returns **2.0**; `NCalls` reads **104** against ROOT's **74**; `_status`'s flags read **0.4**/**0.42** where ROOT reports **0**. Record those three from the standalone Minuit2 oracle (`ROOTSRC=<checkout> sh src/pyminuit2/oracle/build.sh`, the instrument that produced `minuit2-standalone.json`) **before** changing any of them — a number fitted to a test is not parity.
