`testRooAddPdf.cxx` pins how a `RooAddPdf`'s fractions are referred to a range and normalisation set, and how its range projection is cached. The engine now stores the fixed reference range in a `ref_coef_range` string attribute, projects the coefficients by the ratio of the target and reference range shares, and skips projection when the two ranges are identical. The same test also needs a copied `RooWorkspace` to own a deep copy of its nodes, `RooCurve::isIdentical` to compare a curve's interior points, and `RooFit::Evaluator` with no columns to answer one scalar value.

## Fixed ranges and normalisation sets

`RooAddPdf::fixCoefRange` names the range fractions refer to, while `fixCoefNormalization` stores `ref_coef_norm` by name. `selectNormalizationRange` and `selectNormalization` keep an existing choice unless forced; `RooAbsReal::fixAddCoefNormalization` and `fixAddCoefRange` walk `getComponents()` and forward to each density's `selectNormalization` and `selectNormalizationRange`. The base versions on a plain density are no-ops. In a ranged likelihood, `SumCoefRange` fixes the coefficient range before the NLL is built, and the ranged sum's two component normalisation integrals are attached to the likelihood's server tree.

An oracle probe showed that a leaf density's `setNormRange` re-bases its value and integrals (`Polynomial::sig` goes from 0.00024 to 0.48), whereas a `RooProdPdf`'s does not change its observable values, and setting a range after the first evaluation changes the parent sum but not that already-built leaf integral. The engine honours components' own normalisation ranges only when the caller passes an explicit range; `None` takes the density's `_norm_range`, while the empty string is the default range.

```mermaid
flowchart LR
    A[fixCoefRange] --> B[ref_coef_range]
    C[Range r in likelihood] --> D{target == reference?}
    B --> D
    D -->|yes| E[no projection]
    D -->|no| F[shares target / shares reference]
    F --> G[renormalise coefficients]
```

## Copy, evaluator and curve identity

`RooWorkspace(const RooWorkspace&)` deep-copies the workspace dictionary so the copy's variables and models are distinct from the source's; `Evaluator.run()` with no input columns evaluates its model once at the current variable values and returns a one-element span. `RooCurve::isIdentical` compares points `2 .. n-2` (skipping the first two and last two), interpolating one curve at the other's x and reporting `RooCurve::isIdentical[...] Y tolerance exceeded` when verbose.
