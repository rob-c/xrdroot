A simultaneous density's likelihood and plot need three separate minimisations of the
index category: which channels a category range keeps, which ranges a split-range fit
gives each channel, and which state a projection slice names. `testRooSimultaneous.cxx`
pins all three against ROOT 6.40.

## What the layer has to do

- `RooSimultaneous.channel_terms` counts every channel the category range keeps, even
  one with no events, before summing only those with events. `_in_category_range`
  mirrors `RooCategory::isStateInRange`: an empty or missing range set keeps all
  channels, an unknown range keeps none, and otherwise `range_indices` decides.
- `SplitRange()` is implemented in the likelihood path, not `compileForNormSet`:
  `RooNLLVar` masks events per channel using `component_range(range, True, label)`
  (ROOT's `getRangeNameForSimComponent`), normalises each channel in that range, and
  `_fit_range_attributes` skips the ordinary `fitrange` attribute.
- `generate(x, proto)` treats a second positional `RooAbsData` as `ProtoData`;
  `ExpectedData()` passes through `split_events` and defines a missing category state
  with `pyroofit.data.slices._define`.
- A likelihood's `value_leaves` and `_chosen_or_not` are its `getParameters` set, so a
  `RooAddition` over a likelihood has no observables among its parameters.
- `CompileContext`, `RooAbsArg.treeNodeServerList` and `compileForNormSet` are the
  minimal compiled-model surface the ConditionalProdPdf test calls.
- `RooSimultaneous.plotOn` sends an `Asymmetry` naming the index category to the plain
  PDF plot, refuses a missing `ProjWData` with ROOT's ERROR and draws nothing, logs the
  averaging INFO once, and weights a `Slice` (map or pair) by the slice's weight sum.

```mermaid
flowchart LR
  Sim["RooSimultaneous"] --> Terms["channel_terms"]
  Terms --> Range["_in_category_range"]
  Sim --> NLL["RooNLLVar"]
  NLL --> Split["component_range - SplitRange"]
  Sim --> Gen["split_events"]
  Gen --> Define["_define state"]
  Sim --> Plot["plot_simultaneous"]
  Plot --> Slice["Slice weight sum / Asymmetry"]
```
