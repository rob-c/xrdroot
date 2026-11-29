---
title: "MathMore's 29 special functions are implemented and pinned to ROOT"
kind: "instruction"
summary: "All 29 ROOT::Math MathMore names are implemented and pinned to the oracle (443 members, 0 missing, empty baseline); records the modulus-first elliptic order, doubled Wigner j, and that `expint` is Ei."
tags: [mathmore, core, special-functions, airy, elliptic, zeta, wigner]
created: "2026-11-29T01:37:41.096Z"
updated: "2026-11-29T03:50:25.955Z"
---
`ROOT::Math`'s MathMore surface is measured and **all 29 names are implemented and pinned**: 18 surfaces, 443 members, `missing: 0`, `tools/core_baseline.json` empty again. The whole set agrees with the oracle to between 1e-16 and 2e-9 (the asymptotic Ei), and `tests/test_pyroot_mathmore.py` holds 79 tests over it.

```mermaid
flowchart TB
  H["Math/SpecFuncMathMore.h<br/>29 names"] --> S["tools/core_survey.py"]
  S --> A["ROOT.Math: 29 answered"]
  A --> B["Airy: DLMF 9.4 series in decimal(45),<br/>zeros by bisection"]
  A --> C["elliptic: complete and incomplete,<br/>tanh-sinh, modulus first"]
  A --> D["Ei / E_n: series, CF, DLMF 8.19"]
  A --> E["zeta: Euler-Maclaurin"]
  A --> F["Lambert W: Halley"]
  A --> G["Laguerre, hypergeometric, Kummer U"]
  A --> I["Neumann pair"]
  A --> J["Wigner 3j/6j/9j: Racah with doubled j"]
```

## The three conventions that cost the most to find

- **`expint` is Ei**, not `E_1`: ROOT forwards to GSL's `expint_Ei`, so `expint(1.0)` is 1.895. `expint_n(1, x)` is the one that answers `E_1`.
- **The incomplete elliptic integrals take the modulus first** — `ellint_1(k, phi)`, `ellint_3(n, k, phi)` — the opposite of the classical notation, and `comp_ellint_3(n, k)` forwards `-n` to GSL's own `+n` form. Reading ROOT's `SpecFuncMathMore.cxx` settled it after the numbers alone did not.
- **The Wigner symbols take twice every angular momentum**, GSL's `two_j` convention: `wigner_3j(1, 1, 0, 0, 0, 0)` means `j = 1/2, 1/2, 0` and is zero. On top of that, with every `m` zero the symbol vanishes unless all three `j` are whole *and* their sum is even — which is why `wigner_3j(1, 1, 2, 0, 0, 0)` is zero and not the 0.5198 the Racah sum alone gives. Racah's 6j sum needs `(k+1)!` in the numerator and the 9j is one sum over three 6j symbols in cyclic order.

## Where the digits come from

Airy is the one family whose series cancels badly (at `x = -9` the terms reach 1e14), so `_airy_terms` sums it in `decimal` at 45 digits and rounds once; that also makes the zeros, found by bisection on the value, exact to the last bit of a double. The elliptic integrals and `Pi` use the tanh-sinh rule (`_tanh_sinh`), which follows an endpoint pole that a Gauss rule cannot. `conf_hypergU` is the integral form as one Gauss-Laguerre sum for `a > 0, z > 0`, and answers ROOT's zero for `a <= 0` and a refusal for `z <= 0`, where GSL falls back on the two `M` series.
