A RooFit command argument stores one object per `RooCmdArg.value(index)` slot, so PyROOT's variadic `GlobalObservables(a, b)` — and `ConditionalObservables`, `Constrain` and `ExternalConstraints` — lost every object after the first when xrdroot forwarded each argument separately. `src/xrdroot/pyroot/roofit/commands.py` now packs two or more arguments into one list in `_VARIADIC`, which the command readers already flatten with `as_list`.

## Where it shows

`tests/test_roofit_variadic_commands.py` checks all four names keep both variables and that a single argument remains bare. The constrained simultaneous likelihood test in `tests/test_roofit_teststatistics_likelihoods.py` depends on both global observables reaching the constraint sum.
