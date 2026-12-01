---
title: "A HESSE-zeroed error is not const, and three more fit-refactor defects"
kind: "gotcha"
summary: "Three defects in the concurrent pyminuit refactor, now fixed: free-only covariance reshaped into the full matrix, limits rejecting None, and IsConst reading error<=0 so HESSE-zeroed errors silently dropped parameters from fits."
tags: [minuit2, fits, refactor, isconst, covariance]
created: "2026-11-30T20:14:54.898Z"
updated: "2026-11-30T20:14:54.898Z"
---
Diagnosing the 26 fit-test failures on main found three concrete defects in the concurrent pyminuit refactor, all now repaired (`10a24de5`, 26 → 22 failures, 0 new): **a fit holding a parameter fixed handed its free-only covariance to a result that reshapes it into the full parameter matrix** (`ValueError: cannot reshape array of size 4 into shape (3,3)`); **the limits setter could not take `None` for an unbounded parameter**, which iminuit's contract allows; and **`IsConst()` was `error <= 0`**, so a HESSE that legitimately leaves an error at zero dropped real parameters out of the fit — the instrumented xygaus run showed 5 parameters with only 2 free and `MnHesse` dying on `StopIteration`.

```bash
# the three probes that found them, in the order that narrowed it
pytest -q tests/test_fit_histograms.py::test_keyword_parameters_limits_and_fixed_set_up_the_function_before_the_fit  # reshape ValueError
python -c "
from pyminuit import Minuit
m = Minuit(lambda v: (v[0]-1)**2 + (v[1]-2)**2, (0.1, 0.1), name=('a','b'))
m.limits = (None, (0.0, 3.0))   # TypeError: cannot unpack NoneType"
# then an instrumented _Problem.value printing len(free) vs the parameter states
```

```mermaid
flowchart TD
    A["26 fit-test failures on main"] --> B["reshape (3,3) vs 4 elements: free-only covariance"]
    A --> C["limits setter rejects None"]
    A --> D["IsConst = error <= 0: HESSE-zeroed errors drop parameters"]
    D --> E["xygaus: 5 parameters, 2 free, MnHesse StopIteration"]
    B --> F["_full_covariance embeds, zeros for fixed (fit/minuit.py)"]
    C --> G["None -> (-inf, inf) (pyminuit limits setter)"]
    D --> H["IsConst is a flag, per MinuitParameter.h:38-52"]
    F --> I["26 -> 22 failed, 0 new, oracle 57 green"]
    G --> I
    H --> I
```

## Why the IsConst fix is the load-bearing one

`MinuitParameter.h` lines 38–52: the const flag is set by a *constructor*, never implied by an error — and `MnUserParameters::Add` has no two-argument form, so nothing that adds parameters ever makes one constant. With `IsConst() = error <= 0`, a HESSE pass whose covariance came back degenerate set three parameters' errors to zero (via `max(0.0, covariance)`), `free()` then silently shrank, and every later pass — MnHesse, MnMinos, `_Problem.value` — disagreed about how many parameters the fit had. The instrumented run: `free=2 nonfixed_params=5`.

## What remains red, honestly

22 failures stay: 17 in `test_roofit_fit_minimizer.py` (the refactor's own regressions, uncharacterised), plus 2D-fit values (xygaus now runs but converges `SigmaY` to 0.566 against 1.1 — inside the 2D-guess/2D-fit numerics, a separate diagnosis) and a handful of packaging/value assertions. The next session should triage those the same way: one instrumented run per failure class, C++ source beside it.
