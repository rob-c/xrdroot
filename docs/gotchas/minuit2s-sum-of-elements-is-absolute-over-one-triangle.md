---
title: "Minuit2's sum_of_elements is absolute, over one triangle"
kind: "gotcha"
summary: "Minuit2's sum_of_elements sums ABSOLUTE values over ONE triangle; a signed full-matrix sum makes Dcovar negative, which the descent reads as converged."
tags: [minuit2, pyminuit2, davidon, dcovar, descent]
created: "2026-11-30T20:40:05.662Z"
updated: "2026-11-30T20:40:05.662Z"
---
Minuit2's `sum_of_elements` (math/minuit2/src/MnMatrix.cxx:83) sums `std::abs` over the
`n(n+1)/2` elements a symmetric matrix stores — one triangle, absolute values. A Davidon
port that sums signed values over the full matrix computes a `Dcovar` that can go
negative, and `edm * (1 + 3*dcovar)` then goes negative too, which the descent's
`while edm > edmval` reads as converged: the descent stops one step into a kinked
chi-square and reports a point a whole 0.1 away from where ROOT's own Minuit2 lands.

## What happens

The absolute sum can never be negative, which is exactly why a `Dcovar` never is — and
why a negative one is not a legitimate "the metric barely changed" reading but a broken
share. The tell is narrow: the call sequences match Minuit2 evaluation for evaluation,
the EDMs match to all digits, only `Dcovar` differs — and `Dcovar` is the only quantity
computed from sums of matrix elements.

## What to do

Sum `abs` over the upper triangle: `np.triu(np.abs(m)).sum()`. Verified against
`VariableMetricBuilder`'s level-3 trace: ROOT's first-step `Dcovar = 0.99312` where the
signed sum gives `-1.44691` on identical `delgam`/`gvg` inputs (`47.4727`/`250.363` on
both sides).

```mermaid
flowchart LR
    A[Davidon update] --> B{sum of elements}
    B -->|abs, one triangle| C[dcovar 0.99]
    B -->|signed, full matrix| D[dcovar -1.45]
    C --> E[corrected edm 1.70 - descent continues]
    D --> F[corrected edm -1.42 - descent stops]
```
