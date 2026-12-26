# A finished fit's fitter refuses the next fit's commands

`TVirtualFitter` keeps the fitter of the last fit, a `TBackCompFitter`, in `LATEST` with room 25. A later `TMultiDimFit.Fit` asking `TVirtualFitter::Fitter(None, n)` for fewer parameters gets that finished fit back and its `SET PRINT` is refused, so a test that made a fit without `fresh` broke a later test in the same worker.

## What to do

`tests/conftest.py` adds `_fresh_fitter_state`, an autouse fixture resetting `LATEST` to `{result: None, fitter: None, room: 0}` and `TVirtualFitter._default` to `""` before and after each test through `sys.modules.get("xrdroot.pyroot.core.fitters")`. A process that never imported the module is left alone. `tests/test_conftest_shared_state.py` covers both the reset and the no-module case.
