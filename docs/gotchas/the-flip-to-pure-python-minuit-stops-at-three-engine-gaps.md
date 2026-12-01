---
title: "The flip needs a line-search change the engine's own fixtures must move with"
kind: "gotcha"
summary: "A pure-Python Minuit2 reaches 38/40 fit tests; a drive-by growth step in its line search fixes the fit but breaks 4 of the engine's 56 oracle-pinned tests, so the owner must move the fixtures."
tags: [fitting, minuit2, pure-python, line-search, edm, oracle]
created: "2026-11-29T23:28:06.454Z"
updated: "2026-11-29T23:33:04.500Z"
---
Wiring the pure-Python Minuit2 in place of compiled `iminuit` reaches **38 of `tests/test_fit_histograms.py`'s 40 tests**; the tree is green on the compiled path (40/40 there, 53/53 with `test_fit_graphs.py`). The facade is on `origin/feat/fit-backends` at `0dd081fd`.

```mermaid
flowchart TD
  A["start: amplitude -3.3e6, chi2 1.0e13"] --> B["MnMigrad, one pass"]
  B --> C["19838, sigma on its lower bound<br/>errors 1e-12, IsValid True"]
  C --> D["ROOT asks iterate=1, no simplex"]
  D --> E["facade cannot compensate"]
```

## The gap, measured

`_by_minuit` requests ROOT's own setting — `iterate=1, use_simplex=False` — and the engine's single pass cannot leave a start that far away:

- **`_search` only halves.** It starts at `alpha = 1` and divides (`src/iminuit2/__init__.py:411-433`, `MAX_SHRINKS = 40`), so a direction needing a million times the step never gets it.
- **EDM is satisfied by a tiny metric.** `_settled` is `edm < tolerance` with `edm = 0.5 * |g·B·g|` (`:501-503`) and `_start` seeds `B` from a Hessian diagonal: for an amplitude of 1e6 the curvature is enormous, `B` and `edm` minuscule, and the loop stops with the gradient still huge.
- **`IsValid()` is therefore true far from the minimum**, so retry logic never fires; and 19838 *is* an improvement on 1e13, so "ended worse than it began" does not catch it either.

## A drive-by fix does not survive

Adding a growth phase to `_search` (double the step while it improves, clamp into bounds, then the parabolic foot) gets the fit moving, but it breaks **4 of `src/iminuit2`'s 56 own tests** — `tests/test_iminuit2_oracle.py` pins Minuit2's numbers at 1e-10 and the changed trajectory moves them. The patch was reverted exactly: the engine is back to 56/56 and `git status` shows `src/iminuit2` unmodified. Whoever owns that package has to move its fixtures with the algorithm.

## What the facade carries

`values`, `errors` (`sqrt(errordef)`-scaled), `limits`, `fixed`, `errordef`/`up`, `tol`/`tolerances`, `strategy`, `print_level`, `precision`, `covariance` (`errordef`-scaled), `fmin` with `has_posdef_covar`/`has_made_posdef_covar`/`hesse_failed`/`is_above_max_edm`/`has_reached_call_limit`/`is_valid`, `merrors`, `migrad` (with `iterate` and a simplex retry), `hesse` (five-point Hessian in the facade, pseudo-inverted when singular), `minos` (offsets, not values), `simplex`, `scan`, `nfcn`, `MnPrint`, `MnContours`.
