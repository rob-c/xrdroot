---
title: "Which roofit components can be off-the-shelf, and which cannot"
kind: "decision"
summary: "Off-the-shelf libraries pay only where xrdroot does numeric work (boost-histogram, numba, pyhf, scipy.special), never for analytic paths — 200 RooFit integrals take 0.004 s against SciPy's 0.297 s — and never for RNG streams or persistence."
tags: [roofit, performance, dependencies, scipy, pyhf, numba]
created: "2026-11-29T13:04:36.601Z"
updated: "2026-11-29T13:04:36.601Z"
---
Yes for numeric kernels, no for the object model — and the first thing to know is that replacing an *analytic* integral with SciPy makes it **74× slower**, measured: 200 `RooGaussian` normalisation integrals take **0.004 s** in xrdroot because nothing is integrated (it is analytic), where 200 `scipy.integrate.quad` calls take **0.297 s**. A `PROD` pdf's 20 integrals cost 0.002 s. So "swap in off-the-shelf libraries" is only a win where xrdroot is actually *doing* the work numerically.

```bash
python - <<'EOF'
import time, xrdroot.pyroot as R
w = R.RooWorkspace("w", "b"); w.factory("Gaussian::g(x[-10,10],mu[0],sigma[1])")
g, x = w.pdf("g"), w.var("x")
t0 = time.time(); [g.createIntegral(R.RooArgSet(x)) for i in range(200)]; print("roofit", time.time() - t0)
from scipy import integrate, stats
t0 = time.time(); [integrate.quad(stats.norm.pdf, -10, 0) for i in range(200)]; print("scipy", time.time() - t0)
EOF
```

```mermaid
flowchart LR
    A["a roofit component"] --> B{"does xrdroot do the work numerically?"}
    B -->|"no: analytic, cached"| C["leave it - SciPy is 70x slower here"]
    B -->|yes| D{"is the output compared bit-for-bit?"}
    D -->|"yes: RNG streams, exact integrals"| E["keep xrdroot's own"]
    D -->|no| F["off-the-shelf, with a numeric-equivalence test"]
```

## Where an off-the-shelf library genuinely pays

| component | library (installed?) | why it wins |
|---|---|---|
| binned-likelihood storage and reductions (`roofit/histograms.py`, `binning.py`) | **boost-histogram 1.8.1**, **hist 2.12.1** | C++ histograms: filling, summing and slicing in one call instead of per-bin Python |
| per-entry evaluation loops (`roofit/pdfs/*`, `pdf.py`) | **numba 0.68.1** | compiles the product/sum/shape evaluation over arrays; the same loops RooFit writes in C++ |
| minimisation (`roofit/fitting`, `minuit.py`) | **iminuit 2.33.0** (already), SciPy `optimize` for constrained cases | Minuit2's own implementation, already the default |
| HistFactory likelihood (`src/xrdroot/histfactory/`) | **pyhf** | the same HistFactory model in NumPy with autodiff backends; validated against ROOT |
| special functions (`cerf.py`, `mathsfuncs.py`) | **scipy.special**, **mpmath** | vectorised `erf`/`lgamma`/`beta` in C — but only where a tolerance, not bit-exactness, is claimed |
| linear algebra (`matrix.py`) | **numpy** (already) | nothing to gain, it is NumPy already |
| data storage (`roofit/data/`) | **pandas 3.0.6** / NumPy | columnar grouping and filtering for `RooDataSet` |

## Where it must not be replaced

- **Random streams.** Toy generation and anything printed after it is compared with ROOT; ROOT's `TRandom3` is a specific Mersenne stream, and NumPy's Generator is a different one. Swapping it breaks every toy-study tutorial at once.
- **Exact integral values.** RooFit's 1-D default is Gauss–Kronrod with a chosen order; a different rule changes the last digits of printed limits.
- **The object model and persistence** — proxies, clients/servers, normalisation sets, `RooWorkspace` writing. No library does this; it *is* RooFit.
- **Anything whose cost is already zero.** The analytics above.

## The order to take

`rs401d`'s cost (`src/xrdroot/roofit/cubature.py::_pair_points`, 2-D normalisation) is **not** a case for scipy.integrate: `dblquad`/`nquad` are slower and less accurate than a specialised cubature for the same rule. It is a case for **caching the normalisation per (range, parameter values)** and **decomposing a product into its 1-D factors** — algorithmic wins, then vectorising the existing rule (the `_evaluator` already supports a vectorised integrand).
