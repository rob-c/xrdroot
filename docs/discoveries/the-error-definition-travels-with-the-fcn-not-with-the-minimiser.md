---
title: "The error definition travels with the FCN, not with the minimiser"
kind: "discovery"
summary: "Minuit2's error definition travels with the FCN, not the application. A facade that stores errordef but passes the raw callable runs every likelihood fit at Up()=1."
tags: [minuit, errordef, likelihood, fits, pyminuit, oracle]
created: "2026-11-30T22:55:44.797Z"
updated: "2026-11-30T22:55:44.797Z"
---
The error definition - `errordef`, 1 for a chi-square and 0.5 for a negative log-likelihood - is in Minuit2 a property of the FCN, not of the application that minimises it: `Minuit2Minimizer` wraps the caller's function and calls `SetErrorDef` on the wrapper, and every `MnMigrad`/`MnHesse`/`MnMinos` asks the function for its `Up()`. An iminuit-style `Minuit` facade that stores `errordef` on itself but hands the raw callable to the applications silently runs every likelihood fit at `Up() == 1`: the seed gradient's assumed curvature `2 * errordef / dirin**2` doubles, the first probe step shrinks by a factor of `sqrt(2)`, and the EDM convergence ask is twice as loose. Every chi-square fit is unaffected, which is why the defect survived a whole port of the builder chain: the pins that would have caught it are likelihood pins.

```mermaid
flowchart LR
    A["Minuit.errordef = 0.5"] -->|"stored, never passed"| B["MnMigrad(raw fcn)"]
    B -->|"wraps as FCN(fcn)"| C["Up() == 1.0 default"]
    C --> D["seed curvature doubled"]
    D --> E["first step / sqrt(2)"]
    E --> F["descent never on ROOT's path"]
```

## The fix

The facade wraps the function once per call - `core.FCN(fcn, up=self._errordef)` - and passes that to every application, exactly as Minuit2's own driver does. MINOS crossings, HESSE's `aimsag`, and the two-point gradient's `dfmin` all read the same `Up()`.

## How it was found

The fraction fitter's oracle-pinned fit landed 70% of a fraction away from ROOT's answer. Tracing both engines' FCN calls side by side showed the very first seed-gradient probe stepping `1/sqrt(2)` of ROOT's - the signature of a doubled `g2`, which is the signature of a doubled errordef. The whole-suite measurement afterwards: 33 likelihood tests fixed (including the CI-red `test_fit_unbinned`), 4 oracle-pinned tests now missing narrowly (their pins need the descent bit-exact, which is the remaining work).
