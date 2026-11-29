---
title: "TF1::Integral sums numerically when the closed form is a nan"
kind: "discovery"
summary: "A closed-form nan (a zero width) makes TF1::Integral sum numerically, so a zero-width Landau reads 0 while a zero-width Gaussian reads nan - pin both layers, not one."
tags: [tf1, integral, landau, gaussian, closed-form]
created: "2026-11-28T22:36:53.667Z"
updated: "2026-11-28T22:36:53.667Z"
---
A shape with no closed form answers **nan** out of `AnalyticalIntegral`, and ``TF1::Integral`` does not pass that nan to the caller: it **integrates numerically instead**. That is why a Landau with a width of zero integrates to **0** (the numeric sum of a spike with no width) while a Gaussian with the same width answers **nan** - ROOT's own numeric integral of a zero-width Gaussian fails inside GSL, so its nan survives. Both were measured on the 6.40.04 oracle.

## What the two routes answer

| call | closed form | `TF1::Integral(0, 1)` |
|---|---|---|
| `TF1("la", "landau")`, params `(1, 0.5, 0.0)` | nan | **0** |
| `TF1("ga", "gaus")`, params `(1, 0.5, 0.0)` | nan | **nan** |
| `TF1("la", "landau")`, params `(1, 0.5, 1.0)` | 0.17633837595136756 | the same value |

The engine mirrors both routes: ``xrdroot.function.analytic.integral`` is the closed-form table (a nan for a width that is not positive), and ``Function.integral`` falls back to the numeric path when that answer is a nan - so it reproduces ROOT's 0 for the Landau and its nan for the Gaussian without special-casing either shape.

```mermaid
flowchart TD
    A["TF1::Integral(a, b)"] --> B["analytical closed form"]
    B -->|"a number"| C["return it"]
    B -->|"nan"| D["sum numerically"]
    D -->|"a finite sum"| E["0 for a zero-width Landau"]
    D -->|"GSL cannot"| F["nan for a zero-width Gaussian"]
```

## Why it is worth knowing

A test that asserts ``TF1("la", "landau").Integral(0, 1)`` is a nan because the *closed form* is one would be wrong, and a test that asserts the closed form is 0 because the integral is would be wrong the other way. Both layers are real and both need pinning separately - ``tests/test_analytic_landau_tails_engine.py`` does exactly that, one assertion per layer, and says which is which.
