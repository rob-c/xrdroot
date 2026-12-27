ROOT's `RooFit::MultiProcess::Config` configures a forked likelihood job, but xrdroot evaluates in this process. `src/xrdroot/pyroot/roofit/multiprocess.py` exposes `MultiProcess.Config` with `LikelihoodJob`'s four task-count fields and the `setDefaultNWorkers`/`getDefaultNWorkers`, `setTimingAnalysis`/`getTimingAnalysis` settings; `setDefaultNWorkers(0)` is ignored, as ROOT ignores it. `LikelihoodWrapper.evaluate` in `LikelihoodMode.multiprocess` splits an unbinned or binned likelihood's events by ROOT's integer sections and a sum's components into half-open task ranges, then starts from the first task's `KahanSum` and adds the rest, matching the rounding of ROOT's job. Serial mode keeps evaluating the whole likelihood.

## Where it shows

`src/xrdroot/pyroot/roofit/teststatistics.py` and `multiprocess.py` are at 100% line and branch coverage through `tests/test_roofit_teststatistics_likelihoods.py`. The translated `testLikelihoodJob.cxx` replay passes all 10 tests.
