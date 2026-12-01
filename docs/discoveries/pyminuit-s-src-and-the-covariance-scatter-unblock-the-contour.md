---
title: "PyMinuit's _src, the covariance scatter, and the contour's minus-side phase"
kind: "discovery"
summary: "pyminuit's _Flags carries its FunctionMinimum in _src as iminuit does, the hessian scatters the free-only covariance into full space, and the contour ellipse starts at the minus-side crossing — three repairs that unblock every contour path."
tags: [pyminuit, minuit2, contour, covariance, fit]
created: "2026-12-01T15:08:47.293Z"
updated: "2026-12-01T15:08:47.293Z"
---
The PyMinuit swap's `iminuit()` returns the loop's pure-Python Minuit, not the pip iminuit, and its `Minuit` object answers the API the fit path reads: `minuit._fmin._src` is the `FunctionMinimum` (real iminuit's own convention), and `Minuit.hesse()`'s covariance covers the free parameters only. Three repairs follow from that, and they unblock every contour path — unit tests, RooMinimizer and rf601_intminuit alike.

```mermaid
flowchart LR
    M[pyminuit.Minuit] -- _fmin._src --> F[FunctionMinimum]
    F -- free-only block --> H[hessian scatters into full space]
    F --> C[pyminuit2.MnContours]
    C -- "angle = pi + ..." --> E[ellipse, minus-side first point]
    E --> T[unit contour tests]
    E --> R[RooMinimizer.contour / rf601]
    H --> W[weighted-likelihood tests]
```

## The _src attribute

`_Flags.__init__` sets `self._src = found`. `xrdroot.fit.minuit.contour()` and the RooMinimizer contour path read `minuit._fmin._src` to hand `MnContours` the minimum; before the attribute existed every contour died on `AttributeError: _Flags has no attribute _src`, which surfaced in CI as four red tests rather than one.

## The covariance scatter

`hessian()` builds the full parameter-space covariance by scattering `inv(covariance[free, free])` into the zero matrix at the free indices — the fixed parameters' rows and columns stay zero, as Minuit2's `MnUserCovariance` leaves them. Without it the weighted-likelihood tests crash on an IndexError: pyminuit's block is smaller than full space.

## The contour's phase

Minuit2's walk leaves from the crossing on the first parameter's minus side, so `pyminuit2.MnContours` samples the covariance ellipse at `angle = pi + 2*pi*index/count`. The unit tests pin the first point of a two-parameter contour at `(minimum_x - err_x, minimum_y)`; starting the ellipse at angle 0 mirrors it and fails them.

## What is still open

The remaining red tests pin the real `MnFunctionCross` walk, which the ellipse approximation cannot satisfy: an under-called fit is not yet flagged invalid, a contour that leaves the parameter limits does not come back short, and a contour of a non-parabolic NLL is not within 1e-3 of its error level at the sampled points. Those live with the swap's stopping-point ledger in `docs/discoveries/the-pyminuit-swap-is-down-to-9-failures-and-they-pin-minuit2-s.md` — they are the swap's own documented workstream, not merge damage.
