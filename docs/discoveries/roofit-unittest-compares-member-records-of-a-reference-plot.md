`RooUnitTest` checks `RooPlot` drawings against a reference ROOT file by reading the plot's member records, not by reconstructing a live `RooPlot`. `src/xrdroot/pyroot/roofit/unit_test.py` reads each reference plot as a mapping (either a plain record or `TOther._xrd`), walks `_items['TList']`, matches `TNamed.fName`, and rebuilds a `RooCurve` from the benchmark `TGraph`'s `fX`/`fY`; a `RooHist` is compared by its bin values. No `RooPlot` file reader exists, so a key-only reader would return a dict.

## Where it shows

The modular `RooRealL` must be named `"likelihood"` with an empty title, as ROOT's `FitHelpers.cxx` does. Otherwise the plotted curve is named `nll_Norm[mu]` instead of the reference's `likelihood_Norm[mu]`, and `testPlot.cxx` fails. `teststatistics.py` now uses that name. `RooUnitTest` refuses `writeRef` mode and cannot yet compare `RooFitResult` or `RooTable` records; other plot item classes are refused by name.

## How to tell it worked

`tests/test_roofit_unit_test.py` covers every line and branch of `unit_test.py`. Replaying `testPlot.cxx` from `/tmp/inv7/work/roofit/roofitcore/test/TestStatistics` with `python -m xrdroot run --no-cache testPlot.cxx` passes `TestStatisticsPlot.RooRealL`.
