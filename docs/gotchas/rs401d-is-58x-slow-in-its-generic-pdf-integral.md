---
title: "rs401d is 58× slow in its generic-pdf integral"
kind: "gotcha"
summary: "rs401d's 125 s fit is the 2-D integral of a RooGenericPdf: 11.6 ms each against ROOT's 0.2 ms, because the formula is evaluated per rule point rather than over the batch."
tags: [performance, roofit, integration, genericpdf, rs401d]
created: "2026-11-29T13:14:39.883Z"
updated: "2026-11-29T13:14:39.883Z"
---
rs401d's cost is the **fit**, and inside the fit it is the 2-D normalisation integral of a `RooGenericPdf`: our `RooAdaptiveIntegratorND` takes **11.6 ms** per integral where ROOT takes **0.2 ms** — 58× — because the generic formula is evaluated **point by point** rather than over the rule's batch.

```bash
# ours
python -c "…createIntegral([Ep,Lp])… for i in range(20): dm.setVal(20+i); integ.getVal()"   # 0.231 s / 20
# ROOT's
~/.local/root-oracle/bin/root -l -b -q rsbench.C                                             # 0.004 s / 20
# where the time is: model building 0.0 s, generate 3.5 s, fitTo 125 s (of a 300 s cap)
```

```mermaid
flowchart LR
    A["rs401d"] --> B["fitTo: 125 s of a 300 s cap"]
    B --> C["likelihood call"]
    C --> D["2-D normalisation integral"]
    D --> E["449 rule points per integral"]
    E --> F["formula evaluated per point: 30 us each"]
    F --> G["11.6 ms per integral, 58x ROOT's 0.2 ms"]
```

## The measurement that localises it

Instrumenting the tutorial at four points gives: model building **0.0 s**, `model.generate` **3.5 s**, `model.fitTo(data, Extended=True)` **125 s**, and the Feldman–Cousins/MCMC sections after it never reached. Inside one integral, `cProfile` shows `roofit/compiled.py` (`<lambda>`) called ~1350 times and `formula/ops.py:real` ~2700 times for 449 rule points — i.e. **about six Python-level formula operations per point** — while `cubature._pair_points`/`_axis_points`/`_corner_points` are each called once per box to build Python lists.

## The three fixes, in order of payoff

1. **Evaluate the generic formula over the whole rule batch** — `_integrand` already hands a `(npoints, ndim)` array to `inner`, but `RooGenericPdf`'s compiled expression is scalar-shaped, so the batch is unpacked point by point. Making the compiled formula numpy-native (as `formula/` already does for `TTree::Draw`) removes ~30 µs per point; ROOT's 0.2 ms is the size of the prize.
2. **Keep the rule points in one array** — `_axis_points`/`_pair_points`/`_corner_points` build Python lists per box; assembling them once and slicing would cut the per-box overhead that shows up 449 times per integral.
3. **Cache the integral per parameter value** — the fit revisits nearby `deltaMSq` values through numerical gradients; a small LRU on (rest-variable ranges, parameter values) would remove the repeats without changing any number.
