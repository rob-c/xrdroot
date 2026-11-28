---
title: "A reference parameter is a Cell, and a contour is 2·H⁻¹"
kind: "discovery"
summary: "Ifit.C's failure was TMinuit passing a list where a translated double& is a cppstd Cell, and TMinuit::Contour needs cov = 2·H⁻¹ (Δcost 1 = one sigma), measured numerically about the simplex minimum."
tags: [tminuit, cells, contour, hilbert, translator]
created: "2026-11-28T20:48:36.410Z"
updated: "2026-11-28T20:48:36.410Z"
---
`Ifit.C` failing at `'list' object has no attribute 'value'` looked like a translator bug in file-scope arrays and was neither: the translation was correct, and the fault was `TMinuit` handing the macro's `fcn` a plain list where a translated `double &f` is a **`Cell`**. And `Contour` is an ellipse of the covariance, with ROOT's factor of two that is easy to get wrong.

```bash
python -m xrdroot run ~/src/.xrdroot-scratch/rootsrc/tutorials/math/fit/Ifit.C    # exit 0
python -m tools.tutorials run --only math/fit/fitcont.C ...                        # UNSUPPORTED -> DIFF
rg -n "class Cell" src/xrdroot/cppstd/cells.py                                     # the by-reference cell
```

```mermaid
flowchart LR
    A["C++ double &f"] --> B["translator emits f.value = chisq"]
    B --> C{"what TMinuit passes as f"}
    C -->|"a list"| D["AttributeError: 'list' object has no attribute 'value'"]
    C -->|"Cell(1e30, 'double')"| E["f.value read back after the call"]
```

## The two lessons

**A reference parameter is a cell.** Whenever xrdroot calls *user* code that a translator produced, an out-parameter must be a `cppstd.cells.Cell`, not a container that happens to be mutable: a one-element list satisfies `f[0] = ...` but not `f.value = ...`, and the failure surfaces inside the user's function, pointing at their file and line rather than at the caller.

**A contour needs `cov = 2·H⁻¹`.** For a cost that is quadratic near its minimum, `Δcost = 1` is one standard deviation, so the covariance is **twice** the inverse Hessian — not its reciprocal-of-two. Getting it wrong shows up as a contour exactly √2 too small (σ = 0.5 where 1.0 was expected), not as an error. The Hessian is measured numerically about the minimum the simplex stopped at: `_diagonal` for each parameter, `_mixed` for the four-corner cross terms.

## What still separates `fitcont.C` from PASS

Only ROOT's fit banner: `FCN=96.6163 FROM MIGRAD STATUS=CONVERGED 62 CALLS 63 TOTAL`, which the contours are drawn over. That is print fidelity in the fit path, not a missing maths feature.
