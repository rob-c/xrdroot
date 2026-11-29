---
title: "Core parity is measured against ROOT's headers, and 166 gaps are closed"
kind: "instruction"
summary: "Use `tools/core_survey.py` (with `tools/core_api.json` and `tools/core_baseline.json`) to measure `core` against ROOT's header API; the first batch closed 166 of 180 gaps, leaving 14 named."
tags: [core, tmaths, random, math, survey, parity, bessel]
created: "2026-11-28T16:40:21.259Z"
updated: "2026-11-28T16:40:21.259Z"
---
`core` now has a measuring instrument and a first batch of the gaps it found is closed: `tools/core_survey.py` compares `ROOT.TMath`, `ROOT.TRandom*`, `ROOT.Math.*`, `ROOT.TGraphDelaunay2D`, `ROOT.TGraphSmooth`, `ROOT.TSpline*` and `ROOT.Math.Delaunay2D` against the members ROOT's own headers declare, and reports what is missing. It began at 180 missing of 362 declared members; this batch closed 166 of them.

```mermaid
flowchart LR
  H["ROOT's headers<br/>TMath.h, TRandom*.h, Math/*.h"] --> M["tools/core_api.json<br/>the spec: class to members"]
  M --> S["tools/core_survey.py"]
  P["this project's objects<br/>ROOT.TMath, ROOT.Math.X, ROOT.TRandom3"] --> S
  S --> R{"has the member, as ROOT spells it<br/>or as this project does?"}
  R -->|yes| D["answered"]
  R -->|no| B["tools/core_baseline.json<br/>the ratchet fails if one is lost"]
  T["tests/test_special.py<br/>ROOT's printed values"] --> P
```

```bash
cd /Users/rcurrie/src/xrdroot
.venv/bin/python tools/core_survey.py --include ~/.local/root-oracle/include   # write tools/core_api.json
.venv/bin/python tools/core_survey.py --missing                                # the gaps, worst first
.venv/bin/python tools/core_survey.py --ratchet tools/core_baseline.json       # fails on a loss
```

## What it measures, and what it deliberately does not

The spec is `tools/core_api.json`: each surface's public member names, extracted from `TMath.h`, `TRandom{,1,2,3}.h`, `Math/{RootFinder,Integrator,GaussIntegrator,GaussLegendreIntegrator,AdaptiveIntegratorMultiDim,BrentMinimizer1D,Delaunay2D,ChebyshevApprox}.h`, `TGraphSmooth.h`, `TGraphDelaunay2D.h`, `TSpline{3,5}.h`. A name counts as answered when the Python object has it as ROOT spells it (`RndmArray`) or as this project writes its own (`rndm_array`).

Left out on purpose: `TKDTree` and `ROOT::Math::KDTree` are class templates PyROOT has no instantiation of, so `ROOT.TKDTree` answers nothing - a translated `TKDTree<int,int>` needs the translator's template support instead. `TMath::Limits<T>::Epsilon`, fdlibm's `EXTRACT_WORDS`/`GET_FLOAT_WORD` and `std::numeric_limits`' `quiet_NaN` are nested-class members and macros a header body mentions, not members of the class asked about (`NOT_MEMBERS`). TObject plumbing (`Clone`, `Print`, `begin`/`end`) is filtered (`PLUMBING`), since Python has `copy`, `repr` and iteration for them.

## What the first batch added

- `xrdroot/special.py` (core, in `ownership.core.modules`): ROOT's own approximations, ported coefficient for coefficient - `DiLog`, `BetaCf`, `RootsCubic`, `BubbleHigh`/`BubbleLow`, `Normal2Plane`/`NormCross`, `Ldexp`, `Hash` (MurmurHash3_x64_128 with ROOT's seed, which is what `TMath::Hash` calls), and the Bessel functions `I0`, `I1`, `K0`, `K1`, `I`, `K`, `J0`, `J1`, `Y0`, `Y1`. `TMath` exposes each under ROOT's name; `tests/test_special.py` pins ROOT's printed values, including both sides of each approximation's switch.
- `ROOT.Math`: `GaussIntegrator`, `GaussLegendreIntegrator` (`xrdroot/numerics/gauss.py`), `BrentMinimizer1D` with ROOT's full method set, `RootFinder.SetMethod`/`Iterate`/`Status` (GSL's own loop), and `AdaptiveIntegratorMultiDim`'s setters. `ROOT.TGraphDelaunay2D` wraps the existing `xrdroot.delaunay.Delaunay`.
- `ROOT.TRandom`: `ReadRandom`/`WriteRandom` (the seed), `GetState`; `TRandom1`: `GetLuxury`, `GetTheSeeds`, `GetTableSeeds`, with `SetSeed2`/`SetSeeds` refused in a sentence because this RANLUX port keeps one seed word, not ROOT's two-word inner state.

## What is still missing, in the order the survey lists it

`TMath`: `LandauI`, `Vavilov`, `VavilovI`, `Voigt`, `StruveH0`/`H1`/`L0`/`L1` (CERNLIB ports), `IsInside`, `ModeHalfSample`. `ROOT.Math.ChebyshevApprox` (`EvalErr`, `Deriv`, `Integral`) and `ROOT.TSpline3` (the class) are untouched. These are in `tools/core_baseline.json`, so the ratchet fails if a further name goes missing while they wait.
