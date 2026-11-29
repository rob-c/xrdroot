---
title: "ROOT's posterior mode is a clipped quotient, not the mean"
kind: "gotcha"
summary: "TEfficiency's posterior mode is (a-1)/(a+b-2) clipped to [0,1] - a 0-of-4 Jeffreys bin is 0 where the mean is 0.25 - and only Beta(1,1) answers its mean."
tags: [tefficiency, bayesian, root-oracle, statistics, posterior-mode]
created: "2026-11-28T18:43:23.046Z"
updated: "2026-11-28T18:43:23.046Z"
---
`TEfficiency::GetEfficiency` with the posterior-mode bit set does not answer the mean of the Beta posterior, and it does not fall back to the mean wherever the posterior has no interior mode either: it answers `(a - 1) / (a + b - 2)` **held inside [0, 1]**, and only a posterior of exactly Beta(1, 1) - where that quotient is 0/0 - answers its mean. Reading ROOT's source is not enough here; three shapes in one oracle run settle it.

## The measured shapes

Two histograms and `TEfficiency e(passed, total)`, `SetPosteriorMode(1)`:

| bin | prior | a, b | quotient | ROOT answers |
|---|---|---|---|---|
| 4 of 7 | flat | 5, 4 | 4/7 | 0.5714285714285714 |
| 0 of 0 | flat | 1, 1 | 0/0 | 0.5 (the mean) |
| 2 of 2 | Jeffreys | 2.5, 0.5 | 1.5/0 | **1** |
| 0 of 1 | Jeffreys | 0.5, 1.5 | -0.5/0 | **0** |
| 0 of 4 | Jeffreys | 0.5, 4.5 | -0.1667 | **0** |
| 4 of 4 | Beta(2, 3) | 6, 3 | 5/7 | 0.7142857142857143 |
| 0 of 5 | Beta(2, 3) | 2, 8 | 1/8 | 0.125 |

So the two ends are a *clip*, not a fallback: a negative quotient is 0 and one above 1 is 1, which is what a division by a zero spread gives as a signed infinity.

```mermaid
flowchart TD
    A["bin of passed = p, tried = t, prior (alpha, beta)"] --> B["a = p + alpha, b = t - p + beta"]
    B --> C{"a + b - 2 == 0 ?"}
    C -- "yes" --> D["only Beta(1, 1): answer a / (a + b) = 0.5"]
    C -- "no" --> E["q = (a - 1) / (a + b - 2)"]
    E --> F["clip q to [0, 1]: -0.5/0 is 0, 1.5/0 is 1"]
```

## Where this repository landed

`src/xrdroot/efficiency.py`'s `values(method=...)` answered the mean wherever either shape was not above one, so every bin with `a == 1` or `b == 1` differed from ROOT - a 0-of-4 bin under a flat prior read 0.1 where ROOT reads 0. `_posterior_mode` is the clipped quotient now, and `tests/test_efficiency_bayes_engine.py` pins all seven rows above against the oracle's numbers.

## What is not modelled

`kShortestInterval` - ROOT's walk over the posterior looking for the narrowest interval - is still refused by name, and `fBeta_bin_params`, when it is given, is indexed from the underflow cell: a pair at index 1 is the first real bin's, as ROOT's own `GetBetaAlpha(bin)` reads the vector.
