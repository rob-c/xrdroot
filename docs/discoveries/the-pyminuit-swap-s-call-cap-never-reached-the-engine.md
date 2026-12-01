---
title: "The PyMinuit swap's call cap never reached the engine"
kind: "discovery"
summary: "The swap's capped-fit failures were not variable-metric fidelity: the caller's MaxCalls was dropped at the engine door, and ROOT's iteration-head check was missing — threading both makes capped fits print ROOT's FVAL, EDM and Nfcn exactly."
tags: [pyminuit, minuit2, fit, call-limit, maxcalls, swap]
created: "2026-12-01T21:16:35.215Z"
updated: "2026-12-01T21:16:35.215Z"
---
A large slice of the PyMinuit swap's "stopping-point" ledger was not variable-metric fidelity at all: the caller's call cap never reached the engine. `RooMinimizer` → `xrdroot.fit.minuit` → `pyminuit.Minuit.migrad(ncall)` → `pyminuit.core.MnMigrad(maxfcn, tolerance)` carried the cap right up to the engine's door — and then every link dropped it: `pyminuit2.MnMigrad.__call__()` took no argument, and the port's `migrad()` hard-coded Minuit's own default `200 + 100n + 5n²`. A fit under `MaxCalls=5` ran to convergence, and the "call limit exceeded" verdict only fired afterwards. The tests that pinned capped fits (`FVAL 102.533, Edm 0.239047, Nfcn 9`) were failing on the call count and the stopping point, not on the descent's numerics.

```text
RooMinimizer(MaxCalls=5) → fit.minuit → Minuit.migrad(5) → MnMigrad(5)
    cap dropped: 31 calls, converged → wrong FVAL/Edm/Nfcn
    cap threaded, head check: 9 calls → FVAL 102.533, Edm 0.239047, Nfcn 9 ✓
```

## Thread the cap

`migrad(fcn, parameters, strategy, tolerance, maxfcn=0)` and `hesse(..., maxfcn=0)` in the port, `MnMigrad.__call__(maxfcn)`, `MnSimplex.__call__(maxfcn)` (its Nelder-Mead loop counts calls against the limit) and `MnHesse.__call__(maximum_calls)` in the adapter, and `made(int(maxfcn))` in `pyminuit.core`'s applications. Zero means Minuit's default, as `MnApplication::operator()(maxfcn, tolerance)` reads it.

## Check the cap at the iteration head

`VariableMetricBuilder` asks the call counter *before* each iteration, so a capped fit stops one iteration past the cap with the state that iteration reached. The port's `_descend` loop checked only on its continue path; `if fcn.calls > maxfcn: break` at the head makes a capped fit print ROOT's own FVAL, EDM and Nfcn, digit for digit.

## What it closed, what it did not

`test_migrad_and_hesse_count_roots_calls` and `test_an_invalid_minimum_prints_its_value_at_six_digits` close exactly, with no new failures anywhere in the fit ledger; the engine's own 78 tests and the standalone-oracle pins stay green. What remains is genuinely the port's rarely-exercised corners — a one-extra-evaluation in the NaN-wall path, the offsetting EDM, SIMPLEX/scan trajectories, status-code mappings — each a separate small delta against the oracle, not one deep mystery.
