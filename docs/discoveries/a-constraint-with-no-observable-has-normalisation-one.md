A constraint pdf with no observable has normalisation 1 — it is a product of probabilities in numbers, not a density of a variable. Normalising one over the parameters it constrains asks for an integral over all of them (25 gammas in one tutorial), which no integrator can do and ROOT never asks for.

## The signal

`rf709_BarlowBeeston.C` died in `AdaptiveIntegratorMultiDim integrates in 2 to 15 dimensions,
not 25.` The refusal was faithful — ROOT's `ROOT::Math::AdaptiveIntegratorMultiDim` does only
2 to 15 dimensions — but the 25-dimensional request was ours.

## Where it came from

`RooHistConstraint` ties a `RooParamHistFunc`'s per-bin gammas to the nominal bin contents.
Our `norm()` normalised it over every variable it depends on, and the gammas are *parameters*
that depend on it — 25 of them. ROOT's class is constructed as
`RooHistConstraint(name, title, phfSet)` with **no observable at all**; a pdf without
observables has an empty norm set, so `getVal()` is the product itself.

The fix is `selfNormalized() -> True` on `RooHistConstraint`, with that reasoning in its
docstring. A Gaussian constraint is unaffected: it *does* observe the parameter it constrains.

## The same shape next door

`RooParamHistFunc`'s value is the bin's own content, so its integral is a sum of bins. Without
`isBinnedDistribution`/`bin_boundaries` the Romberg integrator tried to integrate a step
function and warned 1856 times that it had not converged; with them `RooBinIntegrator` sums,
and the tutorial went from >280 s to 89 s.

## How to tell which of the two you have

Ask what the pdf observes. If it observes nothing, nothing may be integrated; if it observes a
variable whose value is a bin, sum the bins rather than sampling the function.
