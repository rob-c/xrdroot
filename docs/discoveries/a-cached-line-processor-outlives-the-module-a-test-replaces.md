# A cached line processor outlives the module a test replaces

`gROOT.ProcessLine` keeps the callable it first found in `troot._PROCESSOR`, so a test that only replaces `sys.modules["xrdroot.pycint.execute"]` with a fake module can still call the real translator cached by an earlier test. That is ROOT's one-interpreter session behaviour and must stay in production; the test suite has to reset it.

## What to do

`tests/conftest.py` snapshots `troot._PROCESSOR` before each test and restores it afterwards through `sys.modules`, so a worker that ran any ProcessLine test starts the next one without a cached processor. A process that never loaded `troot` is left alone. `tests/test_conftest_shared_state.py` tests both the restore and the no-module case.
