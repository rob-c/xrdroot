---
title: "ROOT fits a Gaussian in 55 calls because Minuit2's gradient costs half ours"
kind: "discovery"
summary: "ROOT's TH1::Fit(\"gaus\") uses 55 FCN calls, xrdroot 127: pyminuit2's Richardson gradient costs 4 FCN/param at a fixed 1e-5 step where Minuit2 costs 2 at the parameter's own error step."
tags: [minuit2, performance, gradient, profiling, roadmap]
created: "2026-11-30T18:38:15.164Z"
updated: "2026-11-30T18:38:15.164Z"
---
ROOT's own `TH1::Fit("gaus")` finishes in **55 FCN calls**; xrdroot's engine takes **127** for the identical fit — and the reason is in the gradient, not the minimiser. pyminuit2's `gradient()` takes **two central differences per parameter** (at `step` and `step/2`, Richardson-combined as `(4·fine − coarse)/3`), which is 4 FCN per parameter per gradient, at a **fixed step of 1e-5**; Minuit2's own `Numerical2PGradientCalculator` takes **one** central difference per parameter (2 FCN), at a step derived from the parameter's own error. Same minimum, 2.3× the calls.

```bash
cd /tmp && cat > rootcalls2.py <<'PY'
import ROOT as R
h = R.TH1F("h", "h", 100, -10., 10.)
rng = R.TRandom3(42)
for _ in range(10_000): h.Fill(rng.Gaus(1.0, 2.0))
h.Fit(R.TF1("gaus", "gaus", -10., 10.), "V")   # Minuit2 prints NCalls per iteration
PY
timeout 300 ~/.local/root-oracle/bin/python rootcalls2.py | grep -E "NCalls"
# seed NCalls = 13 ... iterations +8 each ... NCalls = 55
# the same under xrdroot (hist.Fit(f, "SV")): NCalls = 127
```

```mermaid
flowchart LR
    A["MIGRAD needs grad per iteration"] --> B{"which calculator?"}
    B -->|"pyminuit2 today"| C["2 differences x npar = 4 FCN/param, fixed step 1e-5, Richardson"]
    B -->|"Minuit2 C++"| D["1 difference x npar = 2 FCN/param, step from the parameter error"]
    C --> E["127 calls for a 3-parameter gaussian chi2"]
    D --> F["55 calls"]
```

## Why it was built this way

`src/pyminuit2/__init__.py:374`'s docstring says the Richardson pair lets a weakly-curved parameter settle to `1e-10` instead of the `1e-7` a single difference reaches — accuracy of the gradient itself. But the fitted parameters match ROOT either way (the benchmark's mean and sigma agree to the printed digits), so the extra accuracy is not buying fit quality, only calls.

## The protocol for whoever takes it

1. Read Minuit2's actual rule: `rootsrc/math/minuit2/src/Numerical2PGradientCalculator.cxx` and `DerivativeCalculator.cxx` (the sparse checkout has them) — the step comes from the state's error, not a constant.
2. Reproduce ROOT's NCalls=55 first: the oracle comparison above is the acceptance test for the gradient change.
3. Only then swap the calculator, and re-verify every fit output: parameters to `FIT_REL`, NLL to `NLL_REL`, and `tests/test_fit_verbose.py`'s Minuit2 reports — call counts appear there, so some assertions may need ROOT's own numbers, which is a re-pin, not a loosening.
4. Expected yield: TH1::Fit and the binned NLL are both FCN-count-bound, so 127→55 is ~2.3× on both.

## Where the rest of the gap lives

Per-FCN cost is numpy call overhead on small arrays (the binned NLL's 88 evaluations spread across `fast_exp`, `kahan.extend`, `pdf.value`, `normalized` — no single hot spot), and the fill loop is a Python frame per event (`histbins.Fill` → `hist.fill_one` → `filling.fill_one` → `one_bin` → `_add_one_cell` → `_add_one_terms`, six frames at 2.5 µs). Those need batching or a compiled FCN, not a gradient change.
