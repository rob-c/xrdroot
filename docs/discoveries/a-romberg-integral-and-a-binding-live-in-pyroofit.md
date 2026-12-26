# A Romberg integral and a binding live in pyroofit

ROOT's `testRooRombergIntegrator.cxx` drives two classes that a RooFit workload expects
to find in `ROOT`: `RooRealBinding` turns a `RooAbsReal` into a function over an array of
variable values, and `RooRombergIntegrator` refines a trapezoid or midpoint rule with
Neville extrapolation until its error estimate converges. Both now live in the pyroofit
engine, with their registry entries, and `xrdroot.pyroot.roofit` resolves their names
through the engine registry without a new shim.

## Batched evaluation without changing the arithmetic

The binding can evaluate a whole column through the model's `value(ctx)` method, and the
integrator asks for the points of each refinement as one NumPy array. The summation still
runs left to right in C++'s order, so the rounding matches ROOT; the binding also writes an
in-range variable's value directly and avoids the per-point range check when it is safe.
The new engine tests pin the extrapolation anchors, convergence on a polynomial, the
midpoint rule, a zero-width range and a manual range.
