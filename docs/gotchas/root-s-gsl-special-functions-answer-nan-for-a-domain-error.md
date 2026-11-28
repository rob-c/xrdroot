---
title: "ROOT's GSL special functions answer nan for a domain error"
kind: "gotcha"
summary: "ROOT::Math::sph_legendre and assoc_legendre print a GSLError and return nan for an order past the degree; do not raise ValueError from the factorial, as xrdroot did until round 163."
tags: [legendre, gsl, nan, root-oracle, special-functions]
created: "2026-11-28T17:48:40.215Z"
updated: "2026-11-28T17:48:40.215Z"
---
ROOT's `ROOT::Math::legendre`, `assoc_legendre` and `sph_legendre` are thin wrappers over GSL. Where GSL refuses the arguments it prints `Error in <GSLError>: ... domain error` and ROOT hands back **nan**; the caller then compares a double. So a case ROOT cannot define is nan, not an exception - and code that divides factorials of `l - m` raises `ValueError` where ROOT answers nan.

## The measured cases

| call | ROOT 6.40.04 |
|---|---|
| `assoc_legendre(1, 2, 0.5)` | nan, `domain error` from `gsl_sf_legendre_Plm_e` |
| `sph_legendre(1, 2, 0.5)` | nan |
| `sph_legendre(0, 3, 0.5)` | nan |
| `sph_legendre(2, 3, 1.0)` | nan |

`src/xrdroot/function/legendres.py` answered `math.nan` for an associated order past the degree all along, because `assoc_legendre` checks `m > l` before any arithmetic. The spherical family did not: its normalisation asks `math.factorial(l - m)` *first*, so `sph_legendre(1, 2, theta)` raised `ValueError: factorial() not defined for negative values` where ROOT answers nan. The check now sits where the factorials are, and `tests/test_legendre_polynomials_engine.py` pins all three cases.

```mermaid
flowchart LR
    A["sph_legendre(l, m, theta)"] --> B{"abs(m) > l ?"}
    B -- yes --> C["nan, as ROOT's GSL answers"]
    B -- no --> D["normalise by the factorials, then assoc_legendre"]
```

## How to check one against the oracle

A macro is enough; the value prints with `%.17g` and the `GSLError` lines go to stderr:

```cpp
void fr()
{
   printf("%.17g\n", ROOT::Math::sph_legendre(1, 2, 0.5));
}
```

## Where else this shape appears

The general rule for this repository: a ROOT function that reaches a library which can refuse its arguments returns that library's nan rather than raising, so a refusal here is only right where ROOT itself refuses. Distinguish the two by measuring - the oracle answers in one run.
