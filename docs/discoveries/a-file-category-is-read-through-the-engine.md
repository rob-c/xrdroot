A `RooCategory` key in a ROOT file is not decoded by xrdroot's generic streamer walk. `RooCategory` records hold a `RooRefArray` that ROOT 6.20 files do not describe in their streamer information, so the generic reader refuses; `pyroofit.io.read.read_object` decodes the record once `pyroofit.io.custom` is imported. `xrdroot/file.py` therefore reads `RooCategory` keys through the engine, like `RooDataSet`.

## What the records hold

`RooCategory` v1 and v2 nest an old `RooAbsCategory` whose `_value` and `_types` are `RooCatType` records, then append a `RooCategorySharedProperties` holding `_altRanges`. Version 3 stores `_stateNames`, `_insertionOrder` and `_rangesPointerForIO` (a `map<string,vector<int>>`). `pyroofit.io.custom._category` decodes all three, and `pyroofit.io.variables` turns them into `RooCategory` states and named ranges.

```mermaid
flowchart LR
    V2[RooCategory v1/v2] --> B2[RooAbsCategory v2: _types, _value]
    V2 --> P[RooCategorySharedProperties: _altRanges]
    V3[RooCategory v3] --> B3[RooAbsCategory v3: _stateNames, _insertionOrder]
    V3 --> R[_rangesPointerForIO: map<string,vector<int>>]
```

## Sharing and state semantics

Named ranges are shared by identity: legacy records by `RooSharedProperties._uuid`, version 3 records by category name. `RooCategory`'s bracket operator creates missing states with the next available index, and an invalid active index evaluates from the first inserted state. `RooVectorDataStore` v3–v5 files also carry retired `_weights` and `_curWgt*` members, listed in `io.schema.RETIRED`.

## How to check it worked

Run `testProxiesAndCategories.cxx` from `roofit/roofitcore/test`: all 14 tests pass, including `RooCategory.WriteAndReadBack` and the eight `RooCategoryIO` schema-evolution cases.
