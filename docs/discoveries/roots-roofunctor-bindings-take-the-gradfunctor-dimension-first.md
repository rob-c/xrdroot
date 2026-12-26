RooFit's `RooFunctorBinding`, `RooFunctor1DBinding` and `RooFunctorPdfBinding` take a
`ROOT::Math::GradFunctor` (or `GradFunctor1D`) and call it at the values of their
variables in order. ROOT's `GradFunctor` has two overload shapes: the Python-facing
`(function, gradient, dimension)`, whose gradient returns a number, and ROOT's
`(function, dimension, gradient)`, whose gradient is a `void(const double*, double*)`
writer that fills an output array.

## What to do

- Detect the dimension-first overload by its second argument being a plain integer;
  keep the writer flag on the functor so `Derivative` and `DoDerivative` allocate the
  output array, and preserve the flag in `Clone`.
- A `RooClassFactory::makePdfInstance` expression is the same formula a
  `RooGenericPdf` already evaluates and integrates, so no generated C++ is needed;
  its `makeFunctionInstance` is `RooFormulaVar`. A non-empty custom integral
  expression is refused until it can be honoured.
- `RooFunctorPdfBinding` must initialise `RooAbsPdf`, not `RooAbsReal`, or its
  normalisation fields are missing.
