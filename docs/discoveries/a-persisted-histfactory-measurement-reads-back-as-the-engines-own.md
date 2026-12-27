A `RooStats::HistFactory::Measurement` read from a ROOT file is a member map until a wrapper claims it by class name. Without one, `TFile.Get("meas")` answers a `TOther` with no `GetChannel`, so a macro cannot ask the measurement for its channels or systematics.

## How the readback is put together

The engine's `histfactory.readback.measurement_from` turns the persisted map into the engine's `Measurement`, channels, samples and systematics. xrdroot registers that factory for `RooStats::HistFactory::Measurement` through `pyroot.core.wrapping.register_members`; `xrdroot.pyroot.roostats` imports it. Histograms nested in the map pass through `pyroot.core.wrapping.wrap` first: a raw `pyhist.hist.Histogram` has no `GetName` or `GetBinContent`, while the wrapped one answers as the pyroot histogram a macro expects.

Getters C++ declares as `std::vector` return `_Items`, a `list` subclass with `.size()`, `.empty()`, `.front()`, `.back()` and `.at()`. Older files carry retired members and member-wise `RooCatType` vectors; `io.schema.RETIRED` and the streamer's field-wise reader handle those.
