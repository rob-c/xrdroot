# An old RooArgSet key keeps its shared binnings in a RooLinkedList

A ROOT 6.16 file can store a `RooArgSet` as its own key, outside a `RooWorkspace`. Its `RooRealVarSharedProperties` version 1 keeps named binnings in a `RooLinkedList` (read as a streamed record whose `items` are the binnings), not the current `unordered_map`, and `RooAbsArg` version 7 still streams the retired `_cacheList` and `_eocache` members.

## What reading it needs

- `xrdroot.file` sends `RooArgSet` and `RooArgList` keys to `pyroofit.io.read.read_object`, which walks the key with the file's streamer information.
- `pyroofit.io.collections` registers `RooArgSet`/`RooArgList` makers, building the engine collection from its `_list` and `_name`.
- `pyroofit.io.schema` accepts the two retired `RooAbsArg` version-7 fields only for that version.
- `_named_binnings` reads either the current mapping or the older linked list by each binning's `TNamed` name.
- A snapshot of the read set keeps the shared binning: `x` has `sharedBinning` with bounds `[-5, 10]` and width `10`.
