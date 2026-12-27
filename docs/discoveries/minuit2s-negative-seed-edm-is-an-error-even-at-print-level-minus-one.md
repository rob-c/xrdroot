Minuit2's `VariableMetricBuilder::Minimum` rejects a seed whose EDM is negative and reports `Initial matrix not pos.def.` as an error. ROOT prints that error even when `RooMinimizer` runs at print level -1, while pyminuit2 printed only `W` warning lines and only when a relay raised `MnPrint.global_level`. pyminuit2 now prints errors as `E <where> <text>` at every level. `pyrofit.fitting.minimizer._relayed_minuit` turns `W`/`E` lines into `Warning in <Minuit2>`/`Error in <Minuit2>` on standard error around `MIGRAD`, `SIMPLEX`, `HESSE` and `MINOS`, passing every other byte of output through unchanged; `pyfit.fit.minuit.minuit_messages` relays both letters too.

## Where it shows

The diagnostic comes from pyminuit v2.2.2, the relay from pyrofit v2.3.42 and pyfit v1.2.7; the engine tests cover each layer. The translated `testLikelihoodGradientJob.cxx` replay passes all 28 tests, including the 12 offsetting cases that require the error line.
