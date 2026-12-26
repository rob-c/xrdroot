# A ProcessLine variable outlives the test that declared it

`gROOT.ProcessLine("double twice = 2 * 21.5; &twice;")` declares `twice` in the interpreter's session unit, and every later line runs in that same unit with `Cell(43.0)` still bound to `twice`. `tests/conftest.py`'s `_no_macro_variables` only clears `VARIABLES` and `SESSION`, so a later macro doing `twice(2)` failed with `'Cell' object is not callable`.

## What to do

`tests/conftest.py` adds `_no_session_unit`, an autouse fixture that clears `xrdroot.pycint.interactive.lines._UNITS` after each test through `sys.modules`, and leaves a process without that module alone. The session-unit lifetime is production behaviour and stays; the tests simply start with an empty unit. `tests/test_conftest_shared_state.py` covers both clearing and the no-module case.
