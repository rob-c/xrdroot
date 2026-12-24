---
title: "rs401d's NLL difference is RooFit's compiled integral answering a degenerate constant, broadcast to every event"
kind: "discovery"
summary: "rs401d's FVAL DIFF is solved: the likelihood's clone compiles an integral disjoint from the data to a ratio of range widths, and the batch evaluator broadcasts one value to all events. pyroofit v2.3.5 reproduces it; the tutorial passes."
tags: [roofit, roostats, nll, extended-likelihood, rs401d, fitting, compiled-integral]
created: "2026-12-21T04:31:17.713Z"
updated: "2026-12-24T10:05:00.000Z"
---

`rs401d_FeldmanCousins` once DIFFed on the `FVAL` line the fit prints (ROOT −1143.51
vs xrdroot −1131.34): xrdroot computed the textbook extended NLL — `mu − Σ log m(x_i)` —
exactly, while ROOT's NLL *object* gave something a parameter-dependent few percent away, and
the "deviation" looked history-sensitive. That mystery is solved, and the mechanism is not a
deviation at all: ROOT's likelihood is *correct for the model it actually sums*, and that model
is not the one on the page. The tutorial now passes against the oracle.

## The two halves of the mechanism

A likelihood never sums the density it is handed. `RooAbsOptTestStatistic` clones the pdf
(`cloneTreeWithSameParameters`) and compiles every density server of the clone for the data's
observables (`RooAbsPdf::compileForNormSet`, wrapping each in a `RooFit::Detail::RooNormalizedPdf`).
Two consequences follow, and rs401d hits both:

1. **An integral whose variables are all disjoint from the data's becomes a constant.** Over the
   integral's own variables the wrapper is the reciprocal of its normalisation over the data's
   observables, so the integral comes out as the product of the ranges integrated over divided by
   the ranges normalised over — whatever the density says between them. rs401d's
   `PnmuTone_Int[L]` (the L-projection inside the signal model) is exactly this: a model whose
   coefficient is such an integral has one minimum as written and another, flatter one once
   compiled, and ROOT's printed fit is the compiled one.
2. **The batch evaluator has no kernel for an integral or a projection.** ROOT 6.40's
   `RooNLLVarNew` leaves `RooRealIntegral` nodes to one `evaluate()` that reads the observables'
   *object* values, and the single value it returns is broadcast to every event of the batch:
   for all 692 events the projection answers the same m̂ = 0.021281689645513573, and the NLL at
   (Δm², sin²2θ) = (1.00008, 0.02) is −1143.5130559459608.

```mermaid
flowchart TD
    pdf[the model as written] -- cloneTree + compileForNormSet --> clone[the likelihood's clone]
    clone -- integral disjoint from the data --> deg[degenerate constant:<br/>Δ(integrated ranges) / Δ(normalised ranges)]
    deg -- one evaluate at the observables' object values --> bcast[broadcast to all 692 events]
    bcast --> nll[NLL −1143.5130559459608<br/>= ROOT's printed fit]
    pdf -- textbook integral, per event --> textbook[xrdroot's old NLL:<br/>a different surface, a different minimum]
```

The "history-sensitivity" the first investigation measured was the registry answering for
whichever likelihood was evaluating: fit, profile and toy study share the model, and each has its
own norm set. A per-norm-set registry removes the ambiguity.

## How pyroofit reproduces it (v2.3.5)

- `pyroofit.normsets` — at likelihood construction, `RooNLLVar._compiled_integrals` walks the
  clone's value nodes and registers each bare integral of a density fully disjoint from the
  normalisation set with its degenerate constant; `evaluating(nset)` brackets every NLL
  evaluation, and `RooRealIntegral.compute` answers from the registry for whichever likelihood is
  evaluating. Outside a likelihood the model still integrates as written.
- `RooRealIntegral.compute` and `RooProjectedPdf.value` drop the event context under
  `kernels.active()`, so the one value read at the observables' object values is what every event
  of the batch sees — the broadcast, not the quadrature.
- `RooProfileLL`'s inner migrad runs on every evaluation, and ROOT's setters dirty the value tree
  even when they leave the value as it was: a monotone `touched` counter on each variable, folded
  into the profile's state key, makes a cached profile re-fit (and print its
  `[fitFCN] No discrete parameters…` line) after a redundant `setVal` — which rs401d's
  `LikelihoodIntervalPlot` trace requires: three `[fitFCN]`s, `Nfcn = 85`,
  `deltaMSq = 1.00008 ± 20.6319`, `sinSq2theta = 0.02 ± 0.000213424`.

Both rs401d tutorials now PASS the harness comparison after normalisation (timing lines, the
NLL-object milliseconds, FVAL's last digit, the Edm).

## Decisive numbers to reproduce (clean process, no probes before the NLL)

| point (Δm², sin²2θ) | ROOT NLL object | textbook (the old xrdroot) |
|---|---|---|
| (1, 0.02) | −1143.5130578 | −1094.0512797 |
| (40, 0.006) | −1090.8317110 | −1131.1489195 |
| (10, 0.01) | −1118.5430421 | −1110.6282892 |

The old single-event probe (a one-entry dataset's NLL of 517.7 where the in-place model gives
3.91) was the compiled constant dominating one event — the cheapest reproduction of the
mechanism, and now matched by the registry too.
