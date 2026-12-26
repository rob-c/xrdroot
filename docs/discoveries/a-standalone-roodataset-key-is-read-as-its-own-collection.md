A top-level `RooDataSet` or `RooDataHist` key is read by the RooFit object reader, like a standalone `RooArgSet`, and a ROOT 6.26 file's `RooAbsArg` version 8 record keeps its retired `_eocache` member. The dataset's store answers `RooVectorDataStore` and its name and title from the store names, and a `RooStringVar` stores text events in an object column.

## What the reader does

`xrdroot.file.Directory._read` sends `RooArgSet`, `RooArgList`, `RooDataSet` and `RooDataHist` keys to the `io.roofit_object` plugin, so a dataset in a file is a real dataset rather than an unclaimed `TOther`. ROOT 6.26's RooFit records use older streamer versions: `pyroofit.io.schema.RETIRED` drops `_eocache` for `RooAbsArg` version 8 (and `_cacheList` with it at version 7) before validation. `dataSet_with_errors_6_26_10.root` is ROOT's own `testRooDataSet.cxx` fixture; its two events carry `x` with a symmetric error and `y` with lower and upper asymmetric errors.

`RooAbsData.store()` returns a `RooVectorDataStore` (a `RooAbsDataStore`), because ROOT's own test dynamic-casts the pointer to that class. `_StoreView` takes its `GetName` and `GetTitle` from the dataset's store names, and `RooStringVar` makes `RooAbsCollection.getStringValue` return its text while a dataset keeps text events in a `dtype=object` column.

## Translator consequences

`RooStringVar str("str", "test string", "")` followed by `data.add(str = "str1")` passes the variable, not the string: C++'s class `operator=` returns a reference to the target, so an assignment expression is worth the target object. A dialect's `new_wrapper` lets a translation mark an object built by `new` (`heap_object(...)`), which `RooAbsData.IsOnHeap` reads; a stack-local dataset is unmarked and answers false. The dataset copy constructor copies columns, errors, weights and fresh variable copies.
