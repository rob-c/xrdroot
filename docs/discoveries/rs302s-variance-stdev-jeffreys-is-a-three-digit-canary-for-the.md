---
title: "rs302's variance/stdev/jeffreys is a three-digit canary for the fit path"
kind: "discovery"
summary: "rs302's printed variance=100/stdev=10/jeffreys=0.1 separate errordef-scaling faults (root-two in every error) from stepping faults (Nfcn/Edm) in one run."
tags: [rooffit, minuit2, errordef, hesse, tutorials, canary, fitting]
created: "2026-12-01T01:05:00.124Z"
updated: "2026-12-01T01:05:00.124Z"
---
rs302_JeffreysPriorDemo's first four printed lines are a three-digit check of the whole fit path: an Asimov fit of a Poisson mean must answer `variance = 100`, `stdev = 10`, `jeffreys = 0.1` (ROOT's own `.ref`). Two independent fault classes showed up in those three numbers at once on 2026-11-30: an errordef that never reached HESSE gave `variance = 200` and `stdev = 14.139` — a √2 in every likelihood error, from `MnHesse` scaling by the module constant `UP = 1.0` instead of the FCN's own `Up()`, with the facade never threading `errordef` into the FCN — and a stepping that took 17 calls where ROOT takes 22 (now 21, as the MnLineSearch port lands). When a RooFit fit looks wrong anywhere, run that one tutorial first: it separates scaling faults (√2, √0.5) from stepping faults (a few calls, a last-digit EDM) in three numbers.

```mermaid
flowchart TD
    A["rs302's Asimov fit"] --> B{"variance?"}
    B -->|200 = 2 x 100| C["errordef fault: HESSE scaled by<br/>UP = 1.0, not the FCN's Up() = 0.5<br/>- every likelihood error is root-two"]
    B -->|about 100| D{"Nfcn, Edm?"}
    D -->|"21 vs ROOT's 22"| E["stepping fault: the descent<br/>takes another path than Minuit2's"]
    C --> F["jeffreys = 0.1 only when both agree"]
    E --> F
```

## Why those numbers

The Poisson mean's Fisher information is `1/mu`, so a fit at `mu = 100` of the pdf's own expected data must return a covariance of about 100 — the tutorial prints its determinant, the square root of it, and the square root of the inverted one, which is the Jeffreys prior. A wrong `up` scales the covariance linearly (200 = 2·up with up = 1 instead of 0.5), which the determinant names to three figures; a different minimum shows as `Nfcn` and `Edm` on the lines above them, without touching the determinant.

## The class that needs them

`RooJeffreysPrior` (now `roofit/pdfs/jeffreys.py`) reads the same machinery the tutorial prints from, so it inherits both fault classes: each of its values runs a full Asimov fit, and its one-parameter normalisation integrates it numerically — the adaptive Gauss-Kronrod integrator, which the constructor asks for, one fit per step.
