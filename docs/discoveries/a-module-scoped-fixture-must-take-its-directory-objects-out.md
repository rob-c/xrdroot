# A module-scoped fixture must take its directory objects out

A module-scoped pytest fixture outlives the per-test directory cleanup in `tests/conftest.py`:
its histograms are booked into `gROOT` once, before any test's `_no_directory_objects`
snapshot, and stay in `gROOT`'s list after the module's tests finish - so a later module's
`gROOT.ls()` or `TTree::Draw("x>>h")` sees objects it never made.

## What to do

- Make the fixture yield its dictionary and, in `finally`, call `SetDirectory(None)` on
  every histogram or profile it booked (including profiles, not only `TH1`s).
- A test can drive the fixture's generator directly to check the teardown leaves
  `GetDirectory()` as `None`.
