---
title: "pyminuit2 answers Minuit2's API, and matches ROOT to seven digits"
kind: "discovery"
summary: "pyminuit2 answers MnMigrad/MnHesse/MnMinos/MnSimplex/MnScan in pure Python and matches ROOT's Minuit2 to 7e-11 on a line fit; the oracle recipe is recorded."
tags: [minuit2, pyminuit2, oracle, bfgs, minos, hessian]
created: "2026-11-29T17:47:50.319Z"
updated: "2026-11-29T17:47:50.319Z"
---
`src/pyminuit2/` now answers Minuit2's C++ API in pure Python and is checked against CERN ROOT's own Minuit2: `MnUserParameters`, `MnUserParameterState`, `MnUserCovariance`, `MinuitParameter`, `MnStrategy`, `FunctionMinimum`, `MnMigrad` (BFGS with a parabolic line search and Minuit's EDM), `MnSimplex`, `MnScan`, `MnHesse` and `MnMinos`. Nine tests in `tests/test_pyminuit2_oracle.py` compare it with numbers ROOT 6.40.04 printed, and all pass.

| problem | ROOT Minuit2 | pyminuit2 | agreement |
|---|---|---|---|
| line `[0]+[1]x`, 5 points | a 1.0399999999995875, b 1.9899999999998057 | a 1.03999999992985, b 1.9899999998088713 | 7e-11 |
| line covariance (unscaled) | √0.6, √0.1 | 0.7745966647, 0.3162277646 | 1e-8 |
| `MnMinos` on b | ±0.3162277660 | ±0.3162277660 | 1e-4 |
| exponential `a·exp(-b x)` | 1.9990772385274833, 0.3898816670470743 | 1.9989443691150337, 0.3898876524124162 | 1e-4, and a lower chi² |
| Gaussian `a·exp(-½((x-µ)/σ)²)` | 1.9938866655, 0.0, 0.6493916120 | 1.9956888262, 0.0, −0.6492274103 | 5e-2 |
| Rosenbrock from (−1.2, 1) | minimum (1, 1) | (0.99998, 0.99995), f 8.8e-10 | 2e-5 |

```mermaid
flowchart LR
  migrad["MnMigrad: BFGS + parabolic line search<br/>EDM = g B g / 2"] --> min["FunctionMinimum"]
  hesse["MnHesse: 2·up·H⁻¹"] --> cov["MnUserCovariance"]
  minos["MnMinos: profile, parameter fixed"] --> interval["(par ± err, up)"]
  oracle["ROOT 6.40.04 TF1 fits<br/>recorded in this doc"] -.->|tests/test_pyminuit2_oracle.py| min
```

## Recording the oracle again

```bash
cat > ~/.cache/pyminuit2_oracle.py <<'PY'
import array, ROOT
xs = array.array("d", [0.0, 1, 2, 3, 4]); ys = array.array("d", [1.1, 2.9, 5.2, 6.8, 9.1])
g = ROOT.TGraph(5, xs, ys); f = ROOT.TF1("f", "[0]+[1]*x", 0, 4)
f.SetParameter(0, 0); f.SetParameter(1, 0); g.Fit(f, "Q0N")
print([f.GetParameter(i) for i in range(2)], [f.GetParError(i) for i in range(2)], f.GetChisquare(), f.GetNDF())
PY
~/.local/root-oracle/bin/python ~/.cache/pyminuit2_oracle.py
```

## Two things a reader must know

- **ROOT scales `GetParError` by `sqrt(chi2/ndf)`**; Minuit2's own covariance - what `MnHesse` gives - is un-scaled. The line's slope is 0.31623 before scaling and 0.05972 after, and both are asserted.
- **`sigma` and `-sigma` are the same Gaussian**, so the sign of the width is free: ROOT reports the branch it started on, and this descent may cross zero. The test compares `abs(sigma)`.
