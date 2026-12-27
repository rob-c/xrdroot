`RooAbsReal::createHistogram` of an extended density scales every bin to the density's expected number of events, so a uniform density over `[0, 10]` with 150 expected events and bins `[0, 2.5, 10]` holds 37.5 and 112.5, not unit-normalised bin heights. A plain density's histogram still sums to one.

## What scales the bins

`src/pyroofit/histograms.py::_values` multiplies the density values and bin volumes by `func.expected(nset)` when `func.canBeExtended()` is true. `expected(nset)` is the fit-form expectation that already takes the normalisation set; `expectedEvents(nset)` does not exist in the same form for this path. The oracle confirmed three cases: an extended sum with total 150 sums to 150, a plain uniform sums to 1, and the same extended sum with `Scaling(false)` sums to 1500 because the bin values are no longer normalised before scaling.

```mermaid
flowchart LR
    A[createHistogram of a density] --> B{canBeExtended?}
    B -->|yes| C[values * volumes * expected(nset)]
    B -->|no| D[values * volumes]
```

The regression test is `tests/test_sums_and_projections.py::test_an_extended_density_histogram_is_scaled_to_its_expected_events`, mirrored in `tests/test_roofit_core_real.py`.
