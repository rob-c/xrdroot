---
title: "A basket on file carries flag 0 — ROOT refuses our old 11/12 and how the format was pinned"
kind: "discovery"
summary: "ROOT refused our tree baskets because the on-file TBasket flag must be 0 (not 10+1/10+2); format pinned byte-for-byte against the oracle; one-byte writer fix."
tags: [io, trees, tbasket, writer, oracle, clonetree, file-format]
created: "2026-12-23T18:22:39.235Z"
updated: "2026-12-23T18:22:39.235Z"
---
A tree xrdroot writes could not be read back by ROOT itself: `CloneTree` on our file failed with `Inconsistent length for the entry offset buffer (expected 3 elements, read 1065353216)` — 1065353216 being the bits of float32 1.0, the branch's own first data value. Only the oracle-side tests can see this (`test_tools_io_matrix.py` needs a ROOT install, so CI skips it), and the writer's bytes do not depend on the NumPy version, so it had been latent since commit 09f3ea03 (2026-09-25) introduced the basket-on-file writer.

## The on-file format of a TBasket record

Pinned byte-for-byte against a basket ROOT 6.40.04 wrote itself (an uncompressed leaflist `run[nrun]/F` branch, compression level 0), and against `tree/tree/src/TBasket.cxx`:

```text
[TKey]  nbytes, version(1004), objlen(= data + table), datime, keylen, ...
        keylen covers the KEY AND THE BASKET HEAD (72 in the sample, not 53)
[head]  version(3), fBufferSize, fNevBufSize, fNevBuf, fLast, flag(1 byte)
        fLast = keylen + data length  -- key-relative, where the table begins
        flag  = 0   -- ALWAYS, for a basket on file of its own (80 = offsets generated)
[data]  the entries' bytes
[table] count = fNevBuf + 1, then fNevBuf+1 offsets, THE LAST ONE ZERO
```

## Why ROOT refused ours

`TBasket::Streamer` reading a flag of 1 or ≥11 looks for the offsets table **immediately after the flag byte** and refuses anything else (`entryOffsetSize != fNevBuf` → the error above, with the count read out of the data). A flag of 0 defers the table to the lazy path, which reads it at `fLast` — where both ROOT and xrdroot's reader already look. The one-byte fix in `src/xrdroot/wtree.py::_send` is `flag = _GENERATED if generate else 0`; the old `10 + 1` (tabled) and `10 + 2` (sized) values came from misreading the streamer's inline-basket digits, which no basket-on-file writer ever emits. The flag comments and the two tests that pinned the wrong byte (`test_root_wtree.py`, `test_root_wtree_rows.py`) were corrected with it.

```text
our basket (wrong)                ROOT's own basket (right)
────────────────────────          ───────────────────────────
[key][head ... flag=11]           [key][head ... flag=0]
[data: 1.0f, 2.0f, 3.0f]          [data: 1.0f, 2.0f, 3.0f]
[table count=4, +0]               [table count=4, +0]
        │                                 │
ROOT reads the "count"            ROOT reads the table at fLast,
right after the flag -> 1.0f      count 4 == fNevBuf+1 accepted
-> "expected 3, read 1065353216"
```

## How it was found, in order

The harness's CloneTree child printed the float-bits count (the giveaway that ROOT read data where it wanted the table); numpy 1.26 and 2.4 written files were byte-diffed to rule the environment out; ROOT's own TBasket.cxx gave the reader's flag semantics; a probe macro made the oracle write the same branch uncompressed, and its bytes settled keylen-covers-head, fLast, flag=0, and the table's count-and-trailing-zero. Note for the future: `rootsrc-6.40` is a sparse clone — `tree/tree/src/TBasket.cxx` is not checked out by default (`git show HEAD:tree/tree/src/TBasket.cxx` works, `git sparse-checkout add` of `io/io/src` silently fails).
