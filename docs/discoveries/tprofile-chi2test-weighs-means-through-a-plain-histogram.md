# TProfile::Chi2Test weighs means through a plain histogram

ROOT's `TProfile::Chi2Test` compares two profiles of the same class as
weighted histograms of their bin means, with each mean weighed by the square
of `GetBinError`. Either profile in an error mode other than the error of the
mean is refused with `Chi2 tests need TProfiles in 'error of mean' mode.` and
`0.0`. A plain histogram is accepted only when the option contains `WW`;
anything else gets the `TProfiles need to be tested with the 'W' option...`
error. xrdroot delegates the arithmetic to `pyhist`'s chi-square test by
building a flow-inclusive plain `Histogram` of the profile's values and squared
errors, because the standalone engine's test reads counts and refuses profiles.
The final `WW` probabilities and `CHI2` values match ROOT 6.40.04's oracle to
about 1e-14 in one, two and three dimensions.

## What to do

- Use `_weighted_test_histogram` before calling `pyhist`'s `chi2_test` with
  profile means; do not pass a `Profile` directly.
- Keep the same-class check: a profile of another dimension falls through to
  ROOT's plain-histogram branch, not the weighted profile branch.
