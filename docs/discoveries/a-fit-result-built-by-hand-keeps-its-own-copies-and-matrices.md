`testRooMinimizer` builds a reference `RooFitResult` without fitting and compares it to one Minuit produced with `isIdentical`. That needs the result's setters to copy the parameter lists, and the correlation and global-correlation readers to honour the matrix `fillCorrMatrix` installed.

## What the setters copy

`setConstParList`, `setInitParList` and `setFinalParList` clone every parameter into a fresh `RooArgList`; later changes to the variables the caller passed in do not leak into the result. `setMinNLL` only replaces the minimised value. `fillCorrMatrix(globalCC, corrs, covs)` installs all three arrays: `correlations()` and `global_correlations()` return the given correlation matrix and global coefficients even when `covs` is all zeros, as the test's hand-built covariance is, and `globalCorr(name)` reads the same override rather than recomputing from `_cov`. A subsequent `fill(minimizer)` clears both overrides so a reused result cannot keep stale correlations.

## What SetMatrixArray fills

`TMatrixDSym::SetMatrixArray(data)` writes the flat array row by row into the full square storage. When the symmetric matrix's array is not symmetric it still keeps the elements and emits `Error in <SetMatrixArray>: Matrix is not symmetric after Set`; a symmetric array produces no diagnostic. Both the reference result in `testRooMinimizer` and the fit's own result then agree under `isIdentical(..., 1e-4, 1e-4)` for both CPU and codegen backends.

```mermaid
flowchart LR
    A[setInitParList / setFinalParList] -->|clone| B[RooArgList copy]
    C[fillCorrMatrix] -->|store| D[_corr, _global_corr, _cov]
    D --> E[correlations / globalCorrelations / globalCorr]
    F[fill minimizer] -->|clear overrides| D
```
