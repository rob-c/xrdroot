---
title: "A write through a value reader's pointer is part of its entry"
kind: "discovery"
summary: "A write through TTreeReaderValue's pointer is part of its entry: the settled read must answer from the leaf's block, not re-fetch the stored entry, or (*v)-- is lost."
tags: [ttreereader, mp104, settled-read, readerbuffer, cint]
created: "2026-12-24T06:40:20.552Z"
updated: "2026-12-24T06:40:20.552Z"
---
ROOT's `TTreeReaderValue` proxy reads an entry into memory once and hands `*value` back out of that memory until `Next()` loads the next entry over it — so `(*v)--` and `*v = x` are writes to the CURRENT entry, visible to the next dereference. xrdroot's settled read originally re-fetched the stored entry via `tree._value_at(column, entry)` on every dereference, which stomped any write a translated loop had made through the reader's pointer.

## What happens

The settled read (`_settled_read` in `src/xrdroot/pyroot/trees/reader.py`) answered every `__deref__()` from the immutable batch, so a `store_reference` write through `Get()`'s `ReaderPointer` was lost immediately. mp104's failure mode: `mp_H1_lambdas.C:214 IndexError: index 3 is out of bounds for axis 0 with size 3` — the f77 fix-up decrements `(*fIk)` from 1 to 0, but the re-fetch handed 1 back, so a one-based index hit a zero-based array.

## What to do

The settled read answers from the leaf's `ReaderBuffer` (`buffer.item(0)`), and reloads it (`buffer.reload(entry)`) only when `buffer.entry != tree._read_entry`. This matches C++ reference semantics and is faster on repeated same-entry dereferences (mp104 reads `*fIk` several times per entry). The whole read's `_put` already reloads the buffer per entry (`trees/reading.py`), so `buffer.entry` tracks the current entry in every path.

```mermaid
flowchart LR
    A["(*fIk)-- via store_reference"] --> B["ReaderPointer.write -> buffer or address"]
    B --> C["settled read: buffer.item(0)"]
    C -->|same entry| C
    C -->|Next() moved the entry| D["buffer.reload(entry) over the write"]
    D --> C
```

## Tests

`tests/test_pyroot_trees_read.py::test_a_write_through_a_value_reader_s_pointer_is_part_of_its_entry` (end-to-end through `TTreeReaderValue.Get()`), and `tests/test_cov_e2_trees_io.py::test_reader_settled_read_answers_from_the_leaf_s_block` (the bails: kind change, entry before the first, another tree).
