---
title: "bigaus counts its first parameter in entries, and Minuit2's first step is a tenth of the range"
kind: "gotcha"
summary: "ROOT's bigaus is [0] * a normalised 2-D Gaussian, so p0 is the peak's yield and not its height - bound it in entries, and give every height bound a finite top or MIGRAD takes a 1e11 first step."
tags: [fit, tf2, bigaus, minuit2, limits, workbench]
created: "2026-12-03T11:34:36.955Z"
updated: "2026-12-03T11:34:36.955Z"
---
Fitting a `TF2` to a `TH2` through `xrdroot.fit` (and so in ROOT too) has two traps that bite together when you set parameter bounds. `bigaus` is written `[0]*ROOT::Math::bigaussian_pdf(x,y,[2],[4],[5],[1],[3])`, and `bigaussian_pdf` is a *normalised* density (`1/(2*pi*sx*sy*sqrt(1-rho^2)) * exp(...)`), so `[0]` is what the peak encloses - a yield in entries - while `xygaus`'s `[0]` is its height at the centre. A bound read off the tallest cell (say ten times it) therefore caps a Gaussian's *yield* at a height's worth, and on the demo tree `eta:m` that pins `bigaus` at the bound with a chi-square a third worse than the answer it can reach (`tests/test_gui_bench_surfaces.py`, `test_a_picture_no_two_variable_peak_describes_is_refused_in_a_sentence` and the demo table in the build notes).

The second trap is what a bound is *for* numerically. `xrdroot.fit.hfit._step` gives a bounded parameter a first step of `0.1 * (high - low)`. A height bounded at `1e12` (or `inf`, which Minuit2 accepts but `Function.set_limits` cannot express: `float(None)` raises) is therefore a first step of `1e11`, and the fit returns `status=3` with zero errors or raises `LinAlgError: Eigenvalues did not converge` out of HESSE. `None` for the pair instead drops the bound entirely: then the step is `minuit.default_steps(value)` and the fit converges.

## What to do instead

- Bound a peak's first parameter as `(0.0, HEIGHT_SHARE * sum of the cells the fit was made of)` with `HEIGHT_SHARE = 10` - one number in the right units for both a height and a yield, and finite, so Minuit2's first step stays inside the picture.
- Reach for `Parameter.set_limits`, not `(0.0, inf)`: an infinite end makes `_step` fall back to `default_steps` (harmless) but `viewmacro._limit_lines` would then write `SetParLimits(0, 0.0, inf)`, which is not C++.
- A normalised shape and an unnormalised one must share one bound, so never compute it from `max(cells)`: `bigaus` on the demo tree answers 3936 where the tallest cell is 158.

```mermaid
flowchart LR
  cells["cells the fit was made of"] --> sum["sum of contents"]
  sum -->|"x 10"| bound["height/yield bound<br/>(0, 10 * sum)"]
  bound --> step["Minuit2 first step<br/>= 0.1 * range"]
  step -->|"inside the picture"| migrad["MIGRAD converges"]
  tall["10 * tallest cell"] -->|"wrong units for bigaus"| pinned["pinned on the bound"]
  big["1e12 or inf"] -->|"1e11 first step"| explode["status 3, or HESSE LinAlgError"]
```
