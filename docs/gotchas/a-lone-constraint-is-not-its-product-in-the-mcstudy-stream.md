---
title: "A lone constraint is not its product in the RooMCStudy stream"
kind: "gotcha"
summary: "Generating a constrained parameter from a one-factor RooProdPdf consumes an extra random draw and gives a different value than ROOT's constraint sampling; sample the constraint itself when there is only one."
tags: [roofit, mcstudy, random-stream, prodpdf, tutorials]
created: "2026-12-08T21:24:37.208Z"
updated: "2026-12-08T21:24:37.208Z"
---
Sampling a constrained parameter per experiment in `RooMCStudy` must generate from the constraint p.d.f. itself, not from a `RooProdPdf` wrapping it: the product consumes one extra draw from the same stream and hands back a different value than ROOT does.

```mermaid
flowchart TD
    A[RooMCStudy.run, one experiment] --> B{how many constraints?}
    B -- one --> C[the constraint p.d.f. itself]
    B -- two or more --> D[RooProdPdf mcs_constr_prod]
    C --> E[sample 1 event: Gaus 0.7 0.1 = 0.7998932717609398]
    D --> F[sample 1 event: 0.6565235610585659, one draw later]
    E --> G[generate the events at that f]
    G --> H[f_gen column of fitParDataSet]
    H --> I[RooPullVar: fitted minus f_gen]
```

ROOT's `RooProdGenContext` for a product of one factor draws exactly the factor's first value, while `xrdroot.roofit.pdfs.prodpdf`'s context does not. With the seed 4357 and `RooGaussian(f; 0.7, 0.1)` over `f` in `[0, 1]`, ROOT's first sample is 0.7998932717609398 (the first `Gaus(0.7, 0.1)` of `TRandom3`), and the product gave 0.6565235610585659 — the *second* draw of the same stream.

So `src/xrdroot/roofit/mcstudy.py` uses a lone constraint as it is and wraps only two or more:

```python
pdf = constraints[0] if len(constraints) == 1 else _constraint_product(constraints)
```

`RooGaussian::generateEvent` is rejection sampling on `RooRandom::randomGenerator()->Gaus(mean, sigma)`, so the drawn value is the `f_gen` column that `RooMCStudy::calcPulls` measures a pull against; rf804_mcstudy_constr's first three `f_gen` values are 0.7998932717609398, 0.48584389179781123, 0.7410708305101799.

## Checking it again

`tests/test_roofit_fit_mcstudy.py::test_a_constrained_parameter_is_drawn_from_the_constraint_for_each_sample` holds ROOT's three fits of rf804's model; `test_two_constraints_are_drawn_from_one_product_of_both` covers the two-constraint product. A change to the product's generation moves the single-factor value, and the first test says so.
