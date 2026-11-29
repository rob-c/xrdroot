---
title: "ROOT::Math's free functions are measured and answered in full"
kind: "instruction"
summary: "`ROOT.Math` now answers all 130 free functions the MathCore headers declare (survey: 18 surfaces, 407 members, 0 missing); records what `*_prob`/`*_quant` mean and the Landau/crystalball additions."
tags: [core, roofit, math, landau, survey, buffer, performance]
created: "2026-11-28T22:39:40.431Z"
updated: "2026-11-28T22:39:40.431Z"
---
`ROOT::Math`'s free functions are now measured and answered in full: `tools/core_survey.py` reads the four MathCore headers (`PdfFuncMathCore.h`, `ProbFuncMathCore.h`, `QuantFuncMathCore.h`, `SpecFuncMathCore.h`), and `ROOT.Math` answers all 130 names they declare — 407 members across 18 surfaces, `missing: 0`, baseline `{}`.

```mermaid
flowchart LR
  H["MathCore headers<br/>Pdf / Prob / Quant / SpecFunc"] --> S["tools/core_survey.py<br/>free-function surface"]
  S --> A["ROOT.Math = 130 names"]
  A --> B["existing cdf / quantile / pdf"]
  A --> C["47 old names<br/>#ifdef HAVE_OLD_STAT_FUNC"]
  A --> D["10 new names<br/>landau, negative_binomial, crystalball, bigaussian"]
  D --> E["core: special_vavilov.py<br/>landau_cdf, quantile, xm1, xm2"]
  D --> F["hist: function/rootmath.py<br/>aliases + densities"]
```

## What was missing, and what each name actually means

The gap was 57 names. Forty-seven of them are ROOT's older `*_prob` / `*_quant` family, which `ProbFuncMathCore.h` and `QuantFuncMathCore.h` define **inline inside `#ifdef HAVE_OLD_STAT_FUNC`** — ROOT 6.40's own build does not compile them, so a macro cannot call them in the oracle; the port answers them anyway and pins them the way ROOT defines them. The naming reads backwards until you know it: `*_prob` is the **upper** tail (`X_cdf_c`), `*_quant` the lower (`X_cdf`), `*_prob_inv` is `X_quantile_c` and `*_quant_inv` is `X_quantile`. `breitwigner_quantile(z, gamma)` is `cauchy_quantile(z, gamma/2)`.

The other ten are real maths, and they are in core:

- `landau_cdf` is `TMath::LandauI` rescaled — the same CERNLIB `dislan` — so `landau_cdf(x, xi, x0) = landau_i((x - x0)/xi)`.
- `landau_quantile` is CERNLIB's `ranlan`: a 982-slot table of the quantile at `z = i/1000`, linear interpolation for `70 <= i < 800`, a three-point correction for `7 <= i <= 980`, and two rational forms outside. The table is transcribed into `special_vavilov._LANDAU_QUANTILE`.
- `landau_xm1` / `landau_xm2` are `XM1LAN`/`XM2LAN`, the first two moments; both switch rational forms by argument range and share two substitutions past `v = 200` (`_landau_far_tail`). Their far-left branch has a `1 +` on **both** numerator and denominator — dropping either gives a plausible-looking wrong number.
- `negative_binomial_pdf/cdf/cdf_c` (ROOT's gamma form, and its incomplete-beta relation), `bigaussian_pdf`, `crystalball_integral` (including the `n ≈ 1` logarithmic primitive and the `alpha == 0` value ROOT returns).

## A measured optimisation on the same round

`buffer.gather` — the function every `vector<T>` branch read goes through — used a byte mask for every in-order basket. It now takes three shapes: one slice when the runs abut (the whole-basket case), a byte mask when the runs are in order and more than half the basket is asked for, and an index when they are sparse. Measured on a 64 KB payload: **6× faster** for a full read, **7.9×** for a sparse one. `tests/test_buffer_gather.py` checks all three paths against a plain Python loop.
