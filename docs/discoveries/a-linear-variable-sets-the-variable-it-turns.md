`RooLinearVar` is an lvalue whose value is `slope * variable + offset`; setting it writes the inverse of that relation into the variable it wraps, and its binning is the wrapped variable's binning seen through the live slope and offset. A zero slope logs ROOT's `Eval` error and leaves the value at the offset.

## What the class does

`RooLinearVar` is a derived `RooAbsRealLValue`, not a fundamental variable. Its range is the transformed range of its input variable: a positive slope maps low to low and high to high, a negative slope swaps the ends, and a zero slope collapses both to the offset. `getBinning()` returns a linear view of the input binning: `binWidth(i)` stays `slope * inputWidth(i)` (signed for a negative slope), `array()` is sorted ascending, while `binNumber(x)` maps `x` back through `i` to the input binning. `setVal(value)` calls `setVal((value - offset) / slope)` on the input variable, so the input variable's own range checks still apply and a value outside it raises.

## Why it matters to SPlot

`RooStats::SPlot` sets a yield to zero and one to probe each species' shape, so a yield that is a `RooLinearVar` must invert those probes into its input variable. The engine's linear binning wrapper reads the slope and offset from the owning `RooLinearVar` on every boundary query, as ROOT's mutable `RooLinTransBinning` does; keeping a cached numeric slope would leave the bins behind after a parameter changes. With the class in `pyroofit.registry`, ROOT's `SPlot.UseWithRooLinearVar` test passes.
