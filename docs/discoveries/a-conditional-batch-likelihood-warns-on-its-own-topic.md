A conditional density whose normalisation integral depends on another observable cannot be evaluated from the column alone. ROOT's `RooAbsReal::doEval(EvalContext &)` reports that on the `FastEvaluations` INFO topic as `The class RooRealIntegral does not implement the faster batch evaluation interface.`, which a test captures with `HijackMessageStream(INFO, FastEvaluations)`; the legacy backend falls back silently, and a density whose integral depends only on the observed variable says nothing.

## What else the same ROOT test pins

`RooParametricStepFunction` lives in `roofit/roofit`, not `roofitcore`. Its first `nBins - 1` coefficients are free heights, the last bin's height closes the total area to one, and its plot hint is either side of each interior bin boundary within `relativeXEpsilon`. For PyROOT it needs only a class and an entry in `pyroofit.registry.MODULES`; the xrdroot `LAYOUTS` row matters only to C++ reflection.

A sum's generator context draws one component in proportion to its coefficient, then fills any asked observable that component does not depend on with a uniform draw. Without that fill, `Generator.sample` looks for the missing column and raises `KeyError`; this is what broke `ProblemsWith2DSimultaneousFit` until the sum context kept the missing variable objects.
