---
title: "An object's streamed fBits is its own status bits, never how it was allocated"
kind: "gotcha"
summary: "When writing ROOT bytes, mask kIsOnHeap|kNotDeleted out of fBits and give a histogram kMustCleanup (8) and its functions list kIsOwner|kUseRWLock (0x14000); ROOT 6.40 writes those, older donors do not."
tags: [writer, fbits, tobject, tattmarker, root-6.40, byte-identical]
created: "2026-12-04T19:13:17.460Z"
updated: "2026-12-04T19:13:17.460Z"
---
`TObject::Streamer` streams `fBits & (~kIsOnHeap & ~kNotDeleted)`, so what a ROOT file or a ROOT message holds is the object's own status bits and never how it was allocated — a reader sets those two private bits for itself when it makes the object. Writing the raw in-memory word (`0x03000000` for a live object) makes a message eight bytes off ROOT's for a `TH1F`, and a whole test fails on it.

## What ROOT 6.40.04 actually writes

Measured against `~/.local/root-oracle` on a `TH1F("h","t",10,0,1)`, in a message and in a fresh uncompressed file alike (the two agree):

- the histogram's own `TObject`: `fBits = 0x00000008`, which is `TObject::kMustCleanup` — ROOT adds every histogram it makes to `gDirectory` and `TDirectory::Append` marks what it holds. A `TGraph` gets `0x00000004`, a `TNamed` and a `TAxis` `0`.
- each axis: `0x00000000`.
- the histogram's list of functions: `0x00014000`, which is `TCollection::kIsOwner` (`BIT(14)`) with `kUseRWLock` (`BIT(16)`).
- `TAttMarker` is described as class version **3**; its checksum is unchanged (`0x291D8BEC`), so `winfo.INFOS`'s version had to rise from the 2 an older donor carried.

```text
memory                          stream (ROOT 6.40)
TObject::fBits                  fBits & ~kIsOnHeap & ~kNotDeleted
  0x03000000  live object   ->  0x00000000   plain object
  0x03000008  histogram     ->  0x00000008   kMustCleanup, set by gDirectory
  0x03014000  fFunctions    ->  0x00014000   kIsOwner | kUseRWLock
```

## Where this kit does it

`src/xrdroot/writer.py`: `PRIVATE_BITS` is masked inside `WBuffer.tobject`, `_own_bits` gives a row with `fNcells` (a histogram) `MUST_CLEANUP`, and the `fFunctions` list is written `BITS | USE_RWLOCK | IS_OWNER`.

## The consequence for old donors

Files in `tests/data` written by ROOT 6.08–6.24 hold the *raw* word and version 2, so a byte-for-byte re-write of one is no longer expected to equal the donor: `tests/support.py`'s `as_root_640_writes` states the three differences (masked bit word, `TAttMarker` version, the owning functions list) and the tests compare through it. `tests/data/th1f-key-6.40.root`, which that release wrote, matches to the byte with no adjustment at all.
