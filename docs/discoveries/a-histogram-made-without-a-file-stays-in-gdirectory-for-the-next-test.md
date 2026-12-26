`TH1F("h", ...)` books its histogram in `gDirectory`, which is `gROOT` in memory, and it stays there after the test that made it; a later `TTree::Draw("x>>h")` reuses that same `h` with the first test's bins and entries.

## Keep the directory between tests

`tests/conftest.py` now snapshots the current directory's object list before each test, restores that directory afterwards, and removes every object the test added. Without that cleanup, a test such as `TThreadedObject["TH1F"]` leaves `h` behind and `draw_buffer.C`'s `gDirectory->Get("h")` prints a ten-bin 0..1 histogram instead of its own hundred-bin one, which depends only on which worker pytest-xdist assigns the two tests to.

A module-scoped fixture can open a file and leave the current directory inside it before the per-test fixture even starts - `test_fit_two_variables.py`'s `histograms` fixture does - so the fixture first resets a file directory back to `gROOT` with `forget_file`, then restores whatever file state the test began with. Otherwise the opened read-only file stays `gDirectory` and a later test's `TChain.Write()` fails with "Directory ... is not writable".
