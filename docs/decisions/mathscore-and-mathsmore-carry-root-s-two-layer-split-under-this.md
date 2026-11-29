---
title: "Mathscore and MathsMore carry ROOT's two-layer split under this project's spelling"
kind: "decision"
summary: "mathscore/mathsmore are the canonical layers, mathcore/mathmore re-export the same objects for ROOT's spelling, and MathsMore's seven functions are pinned to ROOT to 1e-15."
tags: [maths, mathscore, mathsmore, naming, shim, components]
created: "2026-11-29T20:20:37.171Z"
updated: "2026-11-29T20:20:37.171Z"
---
ROOT splits its maths into two libraries and this project keeps that split under its own spelling: `xrdroot.mathscore` is the layer `libMathCore` carries (the free functions), `xrdroot.mathsmore` is what `libMathMore` adds, and `xrdroot.mathcore`/`xrdroot.mathmore` re-export them for anyone writing ROOT's spelling. `xrdroot.maths` carries all four names, so `MathsCore is mathscore` and `MathCore` reaches the same functions through the shim - `mathcore.erf is mathscore.erf`, pinned by a test.

```text
xrdroot.function.rootmath          the free functions (libMathCore's)
        |                                    |
        v                                    v
xrdroot.mathscore  (British)          xrdroot.mathcore  (ROOT's spelling, same objects)
xrdroot.mathsmore  (British, new)     xrdroot.mathmore  (ROOT's spelling, same objects)
        \______________  xrdroot.maths  ______________/
                 MathsCore  MathsMore  MathCore  MathMore
```

## What MathsMore actually adds

Not a re-export: seven functions computed from their definitions and pinned to ROOT 6.40.04's own output — `comp_ellint_1/2` (AGM, and the incomplete pair by Gauss-Legendre quadrature), `ellint_1/2`, `riemann_zeta` (Euler-Maclaurin, three correction terms), `expint` (ROOT's name for **Ei**: Maclaurin below 40, and above it the asymptotic series truncated where its terms turn, which is what makes `expint(50)` agree with ROOT to 1e-15), and `lambert_W0` (Halley from a branch-aware start). All seven match the oracle to 1e-15 or better.

## Where the shims live in the contract

All six modules belong to `hist`, beside `xrdroot.maths` and `xrdroot.math`, because they gather `xrdroot.function.rootmath`; putting them in `core` would make `core -> hist`, an undeclared edge the contract refuses.
