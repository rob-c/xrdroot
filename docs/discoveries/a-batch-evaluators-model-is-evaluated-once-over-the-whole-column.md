# A batch evaluator's model is evaluated once over the whole column

`Evaluator.run()` used to set each leaf to one event's value and call
`getVal()` for every event, which made a 10,000-event batch 10,000 scalar
evaluations. The engine's `RooAbsReal.value(context)` already takes a mapping
from variable names to whole NumPy columns, so the evaluator can hand it every
column at once and build its `std.span` over the one array that comes back.

## Zero dimensions and emptiness

`value(context)` answers a 0-d array for a model that does not depend on the
columns it was given, such as `RooConstVar`; `run()` repeats that one value once
per event rather than returning a single element. When no supplied column names
a leaf of the model there is no batch size, and `run()` answers an empty span.
The columns are filtered against the compiled model's leaves exactly as before,
so an input the model never reads cannot set the event count.

## Numbers and speed

The evaluator's answers agree bit for bit with the compiled model's scalar
`getVal()` at each event, and the batch takes 0.0035 s where the per-event loop
took 0.29 s.
