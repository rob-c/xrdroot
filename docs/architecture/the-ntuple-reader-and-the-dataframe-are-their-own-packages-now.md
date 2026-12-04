---
title: "The ntuple reader and the dataframe are their own packages now"
kind: "architecture"
summary: "The ntuple engine split into pyntuple (standalone RNTuple reader, numpy/pandas/awkward/arrow/polars/torch exports) and pyrdf (dataframe over any Source), with xrdroot keeping only doors to them."
tags: [pyntuple, pyrdf, rntuple, components, extraction, convert, jagged]
created: "2026-12-01T16:02:08.754Z"
updated: "2026-12-01T16:02:08.754Z"
---
The ntuple code is now two sibling packages beneath xrdroot, and the split runs along one seam: **what reads, and what analyses**. `src/pyntuple` is a standalone reader of ROOT 7 RNTuples and `src/pyrdf` is a columnar dataframe over anything with a `names()`/`iterate()` pair; xrdroot keeps only doors to them.

```mermaid
graph TD
    P[pyntuple - reader] -->|Jagged, convert| R[pyrdf - dataframe]
    X[xrdroot] -->|hard layer, like xrdclient| P
    X -->|aliases: rntuple engine modules| P
    R -->|to_numpy / to_pandas / to_torch| F[NumPy / pandas / PyTorch]
```

## pyntuple, the reader

It imports **nothing of xrdroot**: the file header and key list, every compression decoder (zlib, lzma, the pure-Python lz4, pre-2005 bare deflate, zstd), the big-endian buffer, the schema, the envelope and the lazy page store are all its own. Its `FormatError(ValueError)` and `UnsupportedFeatureError(NotImplementedError)` are its own too, and a host registers richer subclasses through `errors.use(format, unsupported)` at import — xrdroot passes its `ROOTError` subclasses, so pyntuple raises xrdroot's classes while a stranger's script sees only stdlib exception types. `Jagged` is the rows type and lives there; rows convert to NumPy, pandas, Awkward, Arrow, Polars and PyTorch through `convert()`.

## pyrdf, the dataframe

Its `Source` protocol is two methods — `names()` and `iterate(names, step)` — and pyntuple readers, NumPy columns, pandas frames and hand-written batches all implement it. `RDataFrame.Define`/`Filter` **fork the frame** (ROOT's semantics; in-place mutation poisoned the base frame in the first draft) and take **callables where ROOT takes expression strings** — the 2 345-line TFormula language stays with the wider library. `Count`/`Sum`/`Mean`/`Std`/`Min`/`Max`/`Take` and the histograms reduce the walk, and everything exports through `pyntuple.convert`.

## What xrdroot kept

The **writer** (writing a ROOT file is rootfile machinery), plus doors: `xrdroot.rntuple`'s engine modules are `sys.modules` aliases of pyntuple's, `xrdroot.jagged` and `xrdroot.library` re-export pyntuple's, and `xrdroot.compression` keeps the writing half while the decoding half comes from `pyntuple.compress`. The reader's `from_key` types its arguments as structural Protocols (`KeyLike`, `SourceLike`), so xrdroot's own transport-aware `Key`/`Source` satisfy it without inheritance. Both packages sit at 100 % line-and-branch coverage with their own suites (`tests/test_pyntuple.py`, `tests/test_pyrdf.py`), and the batteries around them pass at exactly the pristine-base failure count. pyformula's parallel `Jagged` copy is the other session's in-flight split — unifying the two homes is future work.
