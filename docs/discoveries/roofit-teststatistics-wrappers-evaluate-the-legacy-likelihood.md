RooFit's test-statistics API is a namespace of wrappers around the same likelihood legacy `createNLL` builds, so xrdroot gives it the same numbers rather than a second engine. `ROOT.RooFit.TestStatistics` exposes `RooAbsL`, `NLLFactory`, `buildLikelihood`, `LikelihoodWrapper`, `SharedOffset`, `WrapperCalculationCleanFlags`, `LikelihoodMode` and `LikelihoodType`; both serial and multiprocess modes evaluate in this process, and the result is a `KahanSum` whose `Sum()` matches the NLL. ROOT's global `SharedOffset` is found through the PyROOT namespace, and pyroofit's factory now builds `ASUM` sums as `RooRealSumPdf` while `RooDataSet.Clone` copies events and weights.

## Where it shows

`roofit/roofitcore/test/TestStatistics/testLikelihoodSerial.cxx` runs all 8 tests PASS. Tests: `tests/test_roofit_teststatistics.py` in xrdroot and `tests/test_asum_and_dataset_clone.py` in pyroofit.
