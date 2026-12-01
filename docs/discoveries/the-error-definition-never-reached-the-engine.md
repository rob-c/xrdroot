---
title: "The error definition never reached the engine, and HESSE threw MIGRAD's gradient away"
kind: "discovery"
summary: "RooFit errors sqrt(2) too large, xygaus stalled at the wild start, HESSE spent 19 calls to ROOT's 10 - one cause: the errordef never reached the engine. Fixed in 66d8b710."
tags: [minuit2, roofit, fits, errordef, hesse, performance]
created: "2026-11-30T22:15:55.880Z"
updated: "2026-11-30T22:15:55.880Z"
---
The fit engine's remaining RooFit deltas came down to one missing hop and three counting defects, all found by measuring the same RooFit Gaussian fit in both kits: **the error definition never reached the engine** (pyminuit stored `errordef` but wrapped the raw callable per call, leaving every engine at its default `up = 1`), **HESSE threw away the gradient MIGRAD had measured** (the state handed down lost `_internal`, so a fresh two-point gradient was measured first: 19 calls where ROOT makes 10), and **RooMinimizer's evalCounter read the driver's count, not the function wrapper's**. After fixing all three (`66d8b710`): MIGRAD 32, +HESSE 42, errors 0.2642917/0.1865368 — ROOT's own numbers to seven digits, measured on the oracle at `~/.local/root-oracle` with `RooRandom.randomGenerator().SetSeed(4357)`.

```bash
# the oracle probe that measured the ground truth, per phase
cd /tmp && cat > roofit_oracle.py <<'PY'
import ROOT as R
R.RooRandom.randomGenerator().SetSeed(4357)
x = R.RooRealVar("x", "x", -10, 10); m = R.RooRealVar("m", "m", 0, -5, 5)
s = R.RooRealVar("s", "s", 2, 0.1, 10)
g = R.RooGaussian("g", "g", x, m, s); data = g.generate(R.RooArgSet(x), 50)
nll = g.createNLL(data); m.setVal(0.3); s.setVal(1.5)
mini = R.RooMinimizer(nll); mini.setPrintLevel(-1)
mini.migrad(); print("migrad:", mini.evalCounter())
mini.hesse();  print("+hesse:", mini.evalCounter(), m.getError(), s.getError())
PY
timeout 300 ~/.local/root-oracle/bin/python roofit_oracle.py
```

```mermaid
flowchart TD
    A["pyminuit.Minuit stored errordef, wrapped the raw fcn per call"] --> B["engine up = 1 everywhere"]
    B --> C["errors sqrt(2) too large: sqrt(2*1*H^-1) not sqrt(2*0.5*H^-1)"]
    B --> D["xygaus from Init2DGaus's wild start stalls: seed g2 and EDM both scaled by up"]
    E["MnUserParameterState dropped _internal at the minimum.UserState hop"] --> F["HESSE re-measured a gradient: 19 calls, ROOT 10"]
    G["evalCounter read minuit.nfcn"] --> H["HESSE/MINOS calls invisible"]
    C --> I["fix 66d8b710: FCN(up_source) wrap + _internal threading + wrapper counter"]
    D --> I
    F --> I
    H --> I
    I --> J["32 / 42 / 0.2642917 / 0.1865368 = oracle"]
```

## Why the errordef wrap also solved the wild start

The previous session recorded xygaus failing from `Init2DGaus`'s −3.3e6 start and called it descent robustness. It was the same bug: `InitialGradientCalculator` builds the metric from `g2 = 2·up/dirin²` and MIGRAD stops on `EDM < 0.002·tol·up` — with `up` stuck at 1 for a likelihood that should be 0.5, both the seed metric and the stop criterion were mis-scaled, and the descent declared a bad point valid. With the wrap, the same fit converges to the oracle's `[143.87, 0.3014, 0.7916, −0.1966, 1.0835]` from the same wild start. **Before diagnosing a minimiser's robustness, check that `up` actually reached it.**

## The pins that settled each fix

- C++ `MnUserParameterState.cxx:121` — errors are `sqrt(2·up·InvHessian(i,i))`: the `2·up` scaling in `_reported` is right; only `up` was wrong.
- `RooNLLVar.h:44` — `defaultErrorLevel() = 0.5` (xrdroot already had it right; the value was just not forwarded).
- `RooAbsMinimizerFcn.cxx:304` — `_evalCounter++` in the wrapper's `operator()`, reset only by an explicit `zeroEvalCount`; `RooMinimizer::migrad` never resets. The strict-xfail on `test_the_call_count_adds_up_over_runs` encoded our old per-run bug and was removed.
- `HessianGradientCalculator.cxx:55` — refine cycles are the strategy's `HessianGradientNCycles` (2 at strategy 1), not a hardcoded 3.

## What remains, with the probe named

MINOS still spends **5065 calls where ROOT spends 66**: our `MnMinos` runs a cold `MnMigrad(self._fcn, parameters, 1, 1e-10)` per probe, while C++ `MnFunctionCross.cxx:117` builds `MnMigrad(fFCN, fState, fStrategy.NextLower())` from the minimum's own state and walks a parabola (`maxitr = 30`, `tlf = 0.01·up`, `tla = 0.01`, `mgr_tlr = 0.05`) — a warm-started port of `MnFunctionCross.cxx` (554 lines) plus `MnMinos.cxx` is the next session's work. Also open: one NaN-log count (9 vs ROOT's 8, `test_a_point_minuit_asks_for_again_has_no_new_errors_to_log`) — check whether `MnFcn` caches the last point ("does not evaluate again at the point it has just evaluated") before touching the logging.
