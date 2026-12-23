---
title: "The three seams behind wave RN1's floor regressions"
kind: "discovery"
summary: "The cell-contract, two-classes-one-name and merger-order seams behind wave RN1's floor regressions — who owns each half and which commit fixed it."
tags: [rntuple, wave-loop, cell-contract, namespaces, merger, pycxx, floor-regressions]
created: "2026-12-21T19:32:51.180Z"
updated: "2026-12-21T19:52:26.596Z"
---
Wave RN1's floor regressions each traced to a specific seam between the engine's new byte-level machinery and the ROOT-facing layer. All are fixed and committed; the reasoning is what a later wave needs, because the same seams will be crossed again.

The wave's endian work made the translator emit `((char *)&val)[b]` as `char_at(cell, b)` for a cell's bytes — a contract the engine named `Cell.ctype` ("the C++ type the macro declared the variable with"). Three pieces were missing, each with a different owner:

```mermaid
flowchart TB
    C["translated ((char *)&amp;val)[b]"] --> char_at
    char_at -->|"is_holding(cell)"| bo[byte_of / set_byte]
    bo -->|"reads cell.ctype"| CT[Cell.ctype contract]
    CT -->|missing on| RFP[xrdroot RFieldPtr - cf17c53]
    CT -->|spelling absent from| DT[pycxx DTYPES - 20a82e4]
    bo -->|"one-byte type answered unsigned"| SG[signedness - 20a82e4]
    NS["ROOT::Internal::RPageSourceFile"] -->|"two classes, one name"| MG[merged class - 8e0289b]
    MGout["merger source order"] -->|"unopenable later source refused too early"| A4[a4e5ba1 defers to its own turn]
```

## 1. The wrapper never answered the contract (`cf17c53`)

xrdroot's `RFieldPtr` opted into the cell contract (`_cint_cell = True`) but never answered `ctype` — its `__getattr__` forwarded the ask into the plain number it holds, and `ntuple_cast` died on `'int' object has no attribute 'ctype'`. Fix: a `ctype` property answering `self.kind.cxx`.

## 2. The engine's type table knew only plain spellings (pycxx `20a82e4`)

`DTYPES` had `char`, `short`, `int`… — a macro declares variables with `<cstdint>` spellings just as readily, and ROOT's own tests do. Fix: the `std::intN_t`/`intN_t`/`size_t` entries.

## 3. A one-byte type's byte was answered unsigned (pycxx `20a82e4`)

`((signed char *)&v)[0]` of `0x80` is −128 in C; `byte_of` answered the raw byte. A one-byte type's only byte is the value, read with the declared signedness — `ntuple_cast`'s TypeCastInt8 and `ntuple_endian`'s Split are the tests that read it. The engine fix was stranded off-branch by a probe checkout during the harvest and cherry-picked back (`20a82e4`); see "A venv copy of uncommitted engine work" for how that was found.

## The namespace seam: two classes, one ROOT name (`8e0289b`)

`RPageSourceFile` existed as **two classes**: reading.py's (entry ranges refused in ROOT's words, sealed pages, the reader's descriptor) and the page-level engine's (clusters a pool reads, no range check). A translated program that names `ROOT::Internal::RPageSourceFile` in full must be answered by one object that does both, as ROOT's one class does — the first resolution attempt (the ntuple `INTERNAL` dict naming reading's class) gave `ntuple_basics` its refusal but took `LoadClusters` from `ntuple_cluster`. The final shape: reading's class **subclasses the engine's**, keeping its own `Attach`, `SetEntryRange`, `GetNEntries`, `GetSharedDescriptorGuard`, `LoadSealedPage` and `Close` while inheriting `LoadClusters` — and `ROOT::Internal` names that merged class. Any name both layers export can shadow the same way; check the `**_pages.INTERNAL` spread for overlaps before adding a name to the ntuple `INTERNAL` dict.

## The merger seam (`a4e5ba1`)

ROOT attaches each page source only at its own turn in the merge, so an *unopenable later source* must not refuse the merge before an *earlier source's corrupted page* has been read — but the schema comparison of later sources must still happen before the destination model is built (a `std::string` prototype this writer cannot declare must not drown a later float field's "type incompatible" refusal). The reconciliation: attach-and-compare up front, but keep an unopenable source's error and raise it at that source's turn in the copy loop.
