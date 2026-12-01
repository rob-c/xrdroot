---
title: "xygaus fails from ROOT's own wild start, and calls it valid"
kind: "discovery"
summary: "The 2D fit's objective, formula and guesses all match the oracle; the descent alone walks from Init2DGaus's -3.3e6 start to chi2 9149 (true minimum 648) and reports valid=True - the engine-alignment port's crispest case."
tags: [minuit2, fitting, xygaus, robustness, diagnosis]
created: "2026-11-30T20:19:54.891Z"
updated: "2026-11-30T20:19:54.891Z"
---
The xygaus failure is now pinned end to end: **the objective is right, the formula is right, and the minimiser is right from a sane start — it is the descent from `Init2DGaus`'s own wild start that walks to a point 14× worse and calls it valid.** From the constant −3.3e6 that ROOT's own guess formula produces, xrdroot's migrad reports `[235.86, 0.30, 0.51, −0.20, 0.57]` at chi2 9149 with `valid=True`, while the true minimum is `[142.39, 0.29, 0.79, −0.20, 1.10]` at 648 — and ROOT's Minuit2 finds it from the same start. Direct `minuit.minimize` from a sane start, with or without hfit's own `_settings`, converges correctly.

```bash
PYTHONPATH=$PWD/src python -c "
# three calls, three answers, one isolated defect
r_sane = m.minimize(fcn, np.array((100, 0.3, 0.8, -0.2, 1.1)), ...)   # -> 647.86  correct
guesses.initial(data, function, function.number)                       # Init2DGaus: constant -3.3e6
r_wild = m.minimize(fcn, np.array(function.parameters), ...)          # -> 9149    wrong, valid=True"
# the oracle: h.Fit(TF2('xygaus'), 'Q') on the same 30x30 histogram
# -> [142.3862, 0.2919, 0.7902, -0.2001, 1.0953]
```

```mermaid
flowchart TD
    A["Init2DGaus constant = -3.3e6 (ROOT's own formula, verified in HFitInterface.cxx:448)"] --> B["engine migrad"]
    B --> C["[235.86, 0.51, 0.57] chi2 9149, valid=True"]
    A --> D["ROOT Minuit2"]
    D --> E["[142.39, 0.79, 1.10] chi2 648"]
    F["sane start 100, 0.8, 1.1"] --> B2["engine migrad"]
    B2 --> G["647.86 - correct"]
```

## What this settles

The remaining 2D-fit failures are not the guess, the objective or the formula — all three were compared against the oracle and match. It is the **descent's robustness from extreme starts**, the same class as the 127→55 call-count alignment: Minuit2's adaptive step machinery (initial gradient from errors, per-parameter step cycles) recovers from the wild start; the custom descent's fixed-step Richardson gradient, parabolic line search and early EDM criterion do not, and the EDM criterion declares `valid` 14× away from the minimum. The port documented at index 380 is the fix; this is its most reproducible failing case, one command long.
