# ROOT's CladStorage is a std::vector over pyfit's gradient and curvature

`ROOT::TFormula::CladStorage` is only `std::vector<Double_t>`, and pyfit's `Function` already computes exact parameter gradients and Hessians. `TFormula::GradientPar` and `HessianPar` reshape the coordinate pointer into pyfit's point, fill the result, and mirror ROOT's resize warning.

## The details that make the comparison pass

- `Function.gradient` returns `(n, npar)` and `Function.curvature` returns `(npar, npar, n)` - row-major over `npar * npar`; a single point is the `[:, :, 0]` slice.
- A formula whose tree lacks exact first derivatives returns `curvature is None`; two-sided differences of the gradients fill that Hessian.
- `breitwigner`'s gamma derivative at `p = [3, 1, 2]`, `x = 0` is mathematically zero; Richardson noise is about `-2e-14`, so derivatives below `1e-12` are snapped to `0.0` as clad's exact zero would be.
- `CladStorage.data()` is a NumPy view; writing through it updates the vector but cannot resize it.
- Short results trigger `Warning in <TFormula::GradientPar>: The size of gradient result is ... Resizing.`, and long results are left at their own size.
