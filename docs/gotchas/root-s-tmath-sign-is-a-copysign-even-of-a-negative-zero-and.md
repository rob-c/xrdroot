---
title: "ROOT's TMath::Sign is a copysign, even of a negative zero, and Binomial answers NaN"
kind: "gotcha"
summary: "TMath::Sign(a,b) is copysign - TMath::Sign(-3,-0.0) is -3 where Sign(3,0.0) is 3 - and TMath::Binomial answers NaN, not 0, where k > n or either is negative."
tags: [tmath, sign, binomial, root-oracle, formula]
created: "2026-11-28T19:33:42.827Z"
updated: "2026-11-28T19:33:42.827Z"
---
`TMath::Sign(a, b)` gives `a` the sign of `b` the way `copysign` does, **including a negative zero**: the 6.40 oracle prints -3 for `TMath::Sign(-3, -0.0)` and 3 for `TMath::Sign(3, 0.0)`, which no comparison against zero can tell apart. And `TMath::Binomial(n, k)` answers ROOT's signaling **NaN** where there is no such choice - `Binomial(5, 7)` and `Binomial(-1, 0)` both print `nan` - not zero.

## What the oracle prints

```
Sign(3,-2)      -3
Sign(-3,2)       3
Sign(3,0)        3
Sign(-3,-0.0)   -3      <- the case a comparison gets wrong
Binomial(5,2)   10
Binomial(5,7)   nan
Binomial(-1,0)  nan
```

```mermaid
flowchart LR
    A["TMath::Sign(a, b)"] --> B{"b = -0.0 ?"}
    B -- "yes" --> C["-|a|, as copysign does"]
    B -- "no" --> D["|a| with b's sign"]
    E["TMath::Binomial(n, k)"] --> F{"n < 0, k < 0 or k > n ?"}
    F -- "yes" --> G["signaling NaN"]
    F -- "no" --> H["math.comb(n, k)"]
```

## Where this repository landed

`src/xrdroot/function/library.py`'s `_sign` compared `b >= 0`, which calls `-0.0` positive, and `_binomial` returned `0.0` for an impossible choice. Both are ROOT's rule now: `np.copysign(np.abs(a), b)` and `math.nan`. `tests/test_function_library_engine.py` pins all seven oracle rows, and `tests/test_function_formula.py`'s `("TMath::Binomial(2,5)", …)` row - which had pinned the old zero - is corrected to `None`, its own spelling for NaN.

## A note on the neighbouring helpers

`TF1::Integral` takes no infinite limit in ROOT, so `function/numeric.py`'s quadrature over `(-inf, inf)` (the range folded onto `(0, 1]` by `x = (1 - t)/t`) has no oracle to compare with; its numbers are the mathematics' - a Gaussian integrates to `sqrt(pi)`, 1.7724538509055159, and each half of the line to `0.886226925452758`.
