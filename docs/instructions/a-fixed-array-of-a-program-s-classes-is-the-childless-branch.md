---
title: "A fixed array of a program's classes is the childless branch the oracle names with its dimensions"
kind: "instruction"
summary: "A fixed array of a program's classes is a childless branch named with its dimensions, holding the elements' records one after another - CannotSplit refuses the array, and the first fill gives the branch kBranchAny."
tags: [writer, split, branches, std-array, ttree]
created: "2026-12-05T23:12:43.038Z"
updated: "2026-12-05T23:12:43.038Z"
---
A fixed array of a program's classes splits as the oracle does: the array's branch is named with its dimensions, childless, holding the whole array's records one after another. `TStreamerElement::CannotSplit` refuses the array (`kAny` or `kObject` with `kOffsetL`), so the member keeps a branch of its own; `WriteFastArray` writes the elements' records with no count between them.

## The shape, measured on the 6.40 oracle

`std::array<B,42> a4` of a split object is the branch `a4[42]`: `fID` the member's, `fType` 0, one leaf typed `edm2::B` with the array's length in `fLen`, no branches under it - and `kBranchAny`. The bit is the first fill's `InitializeOffsets` law again (a childless sub-branch whose streamer type is past `kObject`), and it holds for the array's own stype even when the class derives from `TObject`, whose `kBranchObject` the constructor's list never gives an array.

```mermaid
flowchart LR
    A["std::array<B,42> a4"] --> C["CannotSplit: kAny + kOffsetL"]
    C --> D["branch a4[42]: childless, one leaf typed B"]
    D --> E["entry = 42 records, no count between"]
    E --> F["kBranchAny by InitializeOffsets - always, even TObject-derived"]
```

## The read puts the objects back into the array

The leaf's length says the count; each element reads as the record its class streams. The array member is then refilled with the objects, each converted to the class the session declares - and a `std::array` nested in another takes its flat run of values chunked by the width the element's own type declares, because the array's constructor takes a count: `push_back` of the number 3 on an array of arrays makes an element of three zeros, the C++ `vector<int>(3)`.
