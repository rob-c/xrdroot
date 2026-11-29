---
title: "A leaf-list column is one branch, and the only one that carries a compression"
kind: "gotcha"
summary: "A tuple of names as a column's length writes one TBranch with a leaf per name (title Signal/i:bg0/i), the only kind that takes compress(); a reader sees the leaves as columns."
tags: [wtree, tree, leaf-list, branch, compression, io]
created: "2026-11-29T00:22:04.685Z"
updated: "2026-11-29T00:22:04.685Z"
---
A `TTree` column whose entry is a list of *named* values is written as **one branch per column**, with one leaf per name — `TTree.Branch("scores", &array, "Signal/I:bg0/I")` is `TBranch "scores"` with leaves `Signal` and `bg0` — and it is the only column kind in this kit's writer that carries a **compression setting**, because ROOT's `TBranch::SetCompressionSettings` is a branch whose baskets are its own. Every io module now has a test for it: `tests/test_io_tails_engine.py` writes two leaf-list columns, compresses one at 404 (LZ4 level 4) and reads both back.

## How the spec is written

`WritableDirectory.tree`'s `columns` maps a name to `(typecode, length)`, and `length` has four shapes: `None` for a value per entry, a counter's name, an `int` count, or — the one that makes a leaf list — a **tuple of names**.

| length | `wtree._length` answers | the writer makes |
|---|---|---|
| `None` | `"n<name>"`, a counter | one value per entry |
| an `int` | the `int` | a fixed array |
| `"n<name>"` | the name | rows sharing one counter |
| `("Signal", "bg0")` | `tuple(length)` | **one branch, one leaf per name** |

```mermaid
flowchart LR
    A["columns = {'scores': ('i', ('Signal','bg0'))}"] --> B["_column_of: length is a tuple"]
    B --> C["_Record(name, typecode, leaves)"]
    C --> D["title = 'Signal/i:bg0/i'"]
    C --> E["compress(column, 404) is allowed here only"]
    D --> F["TBranch 'scores', leaves scores.Signal and scores.bg0"]
```

## What a reader sees

The branch's name is the column's, and its **columns are the leaves**: `tree.keys()` is `["scores.Signal", "scores.bg0", "w.one", "w.two"]`, `tree["scores.bg0"].array()` is the values, and `tree["scores"]` is a `KeyError` that lists the leaves — which is ROOT's own behaviour for a split leaf list. The same branch read by `Show` prints one line per leaf.
