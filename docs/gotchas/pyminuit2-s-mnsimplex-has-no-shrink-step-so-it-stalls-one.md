---
title: "pyminuit2's MnSimplex has no shrink step, so it stalls one corner short"
kind: "gotcha"
summary: "MnSimplex builds its corners 0.1 apart whatever the parameter step is and keeps the worst corner when contraction fails, so it stalls at 2.6 where Minuit2 reaches 3.0 — the residual of the iminuit swap."
tags: [pyminuit2, simplex, minuit2, parity, fit, oracle]
created: "2026-11-29T22:27:00.140Z"
updated: "2026-11-29T22:27:00.140Z"
---
`pyminuit2`'s `MnSimplex` stops at **2.6** where compiled Minuit2 stops at **3.0**, and the cause is in its own source, not in the caller: `src/pyminuit2/__init__.py:636` builds the starting simplex with a fixed **0.1** offset on every corner — ignoring the parameter's own step — and `_moved` returns the **worst corner unchanged** when both the reflection and the contraction fail, so there is **no shrink step** and the loop leaves on the spread test with the best corner up to a whole simplex-size away from the minimum.

```text
  MnSimplex.__call__  (src/pyminuit2/__init__.py:636)
    simplex = [values] + [[v + (0.1 if i == corner else 0) ...]]   <- 0.1, not the step
    while steps < MAX_STEPS and spread >= tolerance:
        scored[-1] = _moved(...)          # reflect; if worse, contract; if worse, KEEP
        scored.sort()                     # -> a stalled simplex re-sorts for ever
```

## What that looks like from outside

| test | asserts | we give | Minuit2 gives |
|---|---|---|---|
| `tests/test_pyroot_minuit2.py:121`, `:162`, `:186` | `Value(0) == 3 ± 0.2` | **2.6** | 3.0 |
| `:219` | the scan keeps the lowest point `== 2 ± 2e-6` | **1.80** | 2.0 |
| `:63` | `NFcn() == 74` | **104** | 74 |
| `tests/test_fit_root.py:142`, `:164` | a 4-parameter Gaussian's mean `round(…, 1) == 0` | **0.4**, **0.42** | ≈0 |

Every one is a *minimiser quality* difference: convergence, precision, the scan grid, evaluation accounting. None is a missing `iminuit` name — `state.set_error(i, e)` and `Found._parameters`/`Params()` (commit `4238a252`) were the last two, and adding them left the count at 12 failed of 35.

## The rule this leaves

Fix the engine against the record, never the record against the test. `tests/test_pyminuit2_oracle.py` pins `minuit2-standalone.json`; a change that makes the fit tests green while moving those pinned numbers is caught there, and that is deliberate. Replacing `iminuit` on `xrdroot`'s fit path needs a Nelder–Mead with the parameter step as its initial spread and a shrink step, a scan grid and an `NFcn` accounting matched to a freshly recorded oracle run — `ROOTSRC=<checkout with math/minuit2 and math/mathcore> sh src/pyminuit2/oracle/build.sh` — before `fit/minuit.py` loses the wheel.
