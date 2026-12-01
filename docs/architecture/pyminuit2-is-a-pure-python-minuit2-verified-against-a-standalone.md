---
title: "pyminuit2: a pure-Python Minuit2, verified against a standalone C++ build"
kind: "architecture"
summary: "Plan for pyminuit2: a pure-Python Minuit2 API verified number-for-number against upstream Minuit2 compiled standalone, with no ROOT at runtime."
tags: [minuit2, pyminuit2, sub-project, oracle, standalone, differential-testing]
created: "2026-11-29T17:35:38.578Z"
updated: "2026-11-29T17:35:38.578Z"
---
`pyminuit2` is a pure-Python implementation of Minuit2's own C++ API - `MnMigrad`, `MnUserParameters`, `MnUserParameterState`, `FunctionMinimum`, `MnHesse`, `MnMinos`, `MnScan`, `MnStrategy`, `FCNBase` - living in its own distribution with no ROOT, no cppyy and no compiled extension at runtime. The one place C++ is allowed is the *verification oracle*: upstream Minuit2 is compiled **standalone** from ROOT's `math/minuit2` (it ships `StandAlone.cmake` and `copy_standalone.cmake` for exactly this) into a small CLI that reads a problem and prints the minimum, and the tests compare the two number for number. That is the sense in which pyminuit2 "does for Minuit2 what iminuit does for it": iminuit is the Python binding of one implementation; pyminuit2 is a second, independent implementation held to the first.

```mermaid
flowchart LR
  py["pyminuit2<br/>pure Python: MnMigrad, MnHesse,<br/>MnMinos, MnScan, FunctionMinimum"]
  ref["Minuit2, compiled standalone<br/>no ROOT: cmake math/minuit2"]
  cli["minuit2-oracle<br/>reads a problem, prints the minimum"]
  tests["differential tests<br/>same start, same strategy"]
  root["ROOT oracle (optional)<br/>PyROOT Fit.Fitter for a second opinion"]
  py --> tests
  ref --> cli --> tests
  root --> tests
```

## Why it belongs in this repository, and how it is cut out of it

The `ROOT::Minuit2` survey shows **73 of 106 classes missing**, and they are missing because they must behave as C++ Minuit2 does while this project fits through iminuit. `pyminuit2` is the answer to that: implement Minuit2's API and algorithm directly, keep it free of ROOT, and use the compiled Minuit2 only as a reference. It becomes a sibling product to the `xrdroot` tree - the same shape as the `cxxinpy` cut in `docs/architecture/the-component-sizes-and-which-parts-should-be-their-own-projects.md` - and `xrdroot`'s `ROOT::Minuit2` classes then re-export it rather than wrap iminuit.

## Shape

- `pyminuit2/__init__.py` - the API: `FCNBase`, `MnUserParameters`, `MnUserTransformation`, `MnUserParameterState`, `MnUserCovariance`, `MnStrategy`, `MnMigrad`, `MnSimplex`, `MnScan`, `MnHesse`, `MnMinos`, `MnContours`, `FunctionMinimum`, `MinimumState`, `MinuitParameter`.
- `pyminuit2/algorithm/` - the machinery: `VariableMetricBuilder` (BFGS, Minuit's `MnLineSearch` and `MnParabola`), `SimplexBuilder`, `ScanBuilder`, `MnSeedGenerator`, `NegativeG2LineSearch`, `MnPosDef`, `MnEigen`, `MnGlobalCorrelationCoeff`, the three parameter transformations (`Sin`, `SqrtLow`, `SqrtUp`).
- `pyminuit2/oracle/` - the C++ side, test-only: `CMakeLists.txt` building upstream Minuit2 plus `mit2_oracle.cxx`, a `main()` that reads a JSON problem (`fcn` as coefficients of a small expression language or a `.npy` table) and prints `fval`, parameters, errors, EDM, covariance.
- `tests/` - fixtures generated once by `python -m pyminuit2.oracle.record` into `tests/data/*.json`, so the suite runs without the oracle; a `--refresh` flag reruns the C++.

## Verification protocol

A minimum is pinned by four numbers, not one: the parameter vector, the function value, the EDM, and the covariance matrix. Two implementations agree when, given the same start point, error definition, strategy and tolerance, they reach the same minimum: `|x - x_ref| <= 1e-9 * max(1, |x_ref|)` for a parabolic problem (a line, a Gaussian amplitude), `1e-6` for a Rosenbrock, and the covariance to `1e-6` relative. `IsValid`, the number of calls to `FCNBase`, and the `Minos` interval ends are compared too, because those are where a "looks right" fit differs from Minuit2.

## Phases

1. **Oracle first.** `git -C rootsrc sparse-checkout add math/minuit2`, then `cmake -S rootsrc/math/minuit2 -B ~/.cache/minuit2-build -DCMAKE_BUILD_TYPE=Release` and the `minuit2-oracle` CLI; record three problems (Rosenbrock, a straight line by least squares, a two-parameter chi-square) into `tests/data/`.
2. **Parabolic fits.** `MnUserParameters`, `MnMigrad` with BFGS, `MnHesse`; the line and chi-square fixtures must match to 1e-9.
3. **Limits and strategies.** The three transformations, `Fix`/`Release`, `MnStrategy` 0/1/2, and `MnScan`.
4. **Errors.** `MnMinos` by profile likelihood, `MnContours`, `MnUserCovariance` and `MnPosDef`.
5. **The 73 classes.** Each `ROOT::Minuit2` name the survey lists is answered here, and `xrdroot`'s `ROOT::Minuit2` re-exports it.

## What it must never do

Never call ROOT, cppyy or iminuit at runtime; never ship a compiled artefact; never change an algorithm to make a fixture pass - if a number disagrees with the compiled Minuit2, the compiled Minuit2 is right and the Python is wrong. The oracle's output is a recorded fixture under `tests/data/`, regenerated only by the recording command, exactly as `tools/tutorials` records ROOT's tutorial outputs.
