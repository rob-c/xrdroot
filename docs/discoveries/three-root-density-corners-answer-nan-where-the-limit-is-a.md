---
title: "Three ROOT density corners answer nan where the limit is a number"
kind: "discovery"
summary: "ROOT::Math::fdistribution_pdf(0,2,m) and binomial_pdf at p=0/1 print nan (a 0*log 0), and poisson_pdf(-1,mu) is 1.87e-10 where TMath::Poisson is 0 - xrdroot answers the limit, and TODO.md records it."
tags: [distributions, densities, nan, root-oracle, poisson]
created: "2026-11-28T20:30:54.651Z"
updated: "2026-11-28T20:30:54.651Z"
---
Three of ROOT 6.40's continuous ``ROOT::Math`` densities answer **nan** where the limit is a plain number, and one of them answers a small non-zero where the discrete TMath function it shadows answers **0**. All four were measured on the oracle in one run; a test that asserts the limit instead is asserting the mathematics, and the divergence belongs in ``TODO.md`` rather than copied into the engine.

## The four corners

| call | ROOT 6.40.04 | the limit |
|---|---|---|
| `ROOT::Math::fdistribution_pdf(0, 2, 6)` | **nan** | 1 (`F(2, m)` reaches a finite height at the origin) |
| `ROOT::Math::binomial_pdf(0, 0, 10)` | **nan** | 1 (a chance of 0 makes the count certain) |
| `ROOT::Math::binomial_pdf(10, 1, 10)` | **nan** | 1 (a chance of 1 makes it certain) |
| `ROOT::Math::poisson_pdf(-1, 2.5)` | **1.8657048094941935e-10** | `TMath::Poisson(-1, 2.5)` is **0** |

The three nans are all one shape - ``0 * log 0`` in the log-space formula, which C++ evaluates as nan rather than taking the limit. The Poisson one is different in kind: `ROOT::Math::poisson_pdf` is the **continuous** extension `exp(-mu + x ln mu - lgamma(x + 1))`, defined for every real `x`, while `TMath::Poisson`, the discrete mass a formula's `TMath::Poisson` call reaches, is 0 at a negative integer. Neighbouring values show it: `poisson_pdf(-0.5, 2.5)` is 0.0820849986238988, exactly the mass at 0, and `poisson_pdf(-2, 2.5)` is 0 because `lgamma(-1)` underflows.

```mermaid
flowchart LR
    A["ROOT::Math::fdistribution_pdf(0, 2, 6)"] --> B["0 * log 0 -> nan"]
    C["ROOT::Math::binomial_pdf(0, 0, 10)"] --> B
    D["ROOT::Math::poisson_pdf(-1, 2.5)"] --> E["continuous extension -> 1.87e-10"]
    F["TMath::Poisson(-1, 2.5)"] --> G["discrete mass -> 0"]
```

## What this repository does

`src/xrdroot/function/distributions.py` answers the limit at all four: `f_pdf(0, 2, m)` is 1, `binomial_pdf` at `p` of 0 or 1 is 1 at the certain count, and `poisson_pdf` at a negative integer is 0 - which is what `TMath::Poisson` answers. `tests/test_distribution_guards_engine.py` pins each with ROOT's own value quoted beside it, and `TODO.md` carries the rows so the choice is visible rather than accidental.

The rule for the next reader: **a nan from ROOT's log-space formula is not a number to copy**; check what the discrete or TMath function of the same name answers before deciding, and record which one was chosen.
