ROOT's `hist/hist/test/test_TH1.cxx` exercises four seams that the log called
separate failures: `THLimitsFinder::OptimizeLimits`, `TH1::BufferEmpty`, `TH1::Dump`'s
`*fArray` row, and `ROOT::Experimental::ObjectAutoRegistration*` with a stack
`TDirectory`. They meet in the same translated test.

## What the test assumes

- A translated reference output parameter is a `Cell` only when the dialect's
  `OUT_PARAMETERS` names the method and its arity. `OptimizeLimits` has five
  parameters and writes parameters 1, 2 and 3; `THLimitsFinder` itself is the
  existing `pycanvas.limits.optimize_limits`, and `store`/`load` handle both a
  `Cell` and a Python object with `.value`.
- `TH1::BufferEmpty(action)` is public. `Growth.empty` already did the work;
  `action > 0` lets the buffer go, `action == 0` keeps it marked emptied, and a
  positive action after a zero one resets and refills before letting it go.
- `ROOT::Experimental::ObjectAutoRegistrationEnabled()` defaults to true and
  gates a new histogram's entry into `current_directory()`. The switch lives in
  `histcore`, is consulted by the constructor, `histops._kept` and `Clone`, and is
  exposed through `ROOT.Experimental`.
- A stack `TDirectory` must destroy at block end: `TDirectory` is in the dialect's
  `guards`, and its `_destruct` clears its list, leaves its mother if any, and
  sets `current_directory()` back to the mother or `gROOT`. Without that, the
  next test books its histogram into the previous test's directory.
- `TH1.Dump` still prints the inherited Python member dump, then ROOT's
  `*fArray                       ->0                 [fN] Array of fN floats` row
  the ROOT-5439 assertion searches for.

```mermaid
flowchart LR
  Test["test_TH1.cxx"] --> Limits["THLimitsFinder::OptimizeLimits (Cells)"]
  Test --> Buffer["TH1::BufferEmpty(action)"]
  Test --> Dump["TH1::Dump *fArray row"]
  Test --> Auto["ObjectAutoRegistration switch"]
  Auto --> TDir["TDirectory block destructor"]
```
