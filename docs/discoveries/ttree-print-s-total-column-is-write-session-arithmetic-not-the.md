---
title: "TTree::Print's Total column is write-session arithmetic, not the file's bytes"
kind: "discovery"
summary: "TTree::Print's Total columns are write-session arithmetic (fTotBytes + streamed object lengths), not file counts; ROOT itself prints different numbers before and after the flush."
tags: [ttree, print, totalsize, tree107, write-time]
created: "2026-12-01T13:22:09.425Z"
updated: "2026-12-01T13:22:09.425Z"
---
`TTree::Print`'s "Total Size" columns are not the file's byte counts — they are write-session arithmetic, and ROOT's own numbers differ between the write-time print and a read-back. Matching tree107/123/201's stdout means reproducing ROOT's three formulas exactly, at print time.

## The three formulas (ROOT 6.40 sources)

- **Per-branch column** (`TBranch::GetTotalSize`, tree/tree/src/TBranch.cxx:2200): `fTotBytes` **plus the length of the branch streamed on its own** — `TBufferFile b(kWrite, 10000); this->TBranch::Streamer(b); return fTotBytes + b.Length();` — deliberately only the `TBranch` part, because streaming a `TBranchElement` would drag in pointers to other branches. `fTotBytes` itself grows by `basket->GetObjlen() + basket->GetKeylen()` per basket flushed (TBranch.cxx:607).
- **Header line** (`TTree::Print`, TTree.cxx:7432): `total = skey` (the tree's own key's Nbytes) `+ TTree::GetTotBytes()` (the sum over branches) `+ b.Length()` where `b` is the whole `TTree` streamed into a `TBufferFile`. `File Size` is the zip bytes plus the same `s`.
- **The catch**: `fTotBytes` at write time counts the still-open in-memory basket, whose objlen differs from the flushed one — ROOT's own write-time print of tree107 says `Total Size= 4647` for `ntrack` where reading the same file back prints 4560. The printed number is a property of the writing session, so it cannot be derived from the file alone.

## Where xrdroot stands (dec2.C probe, 3 branches, 1000 entries)

The files themselves are right — the oracle reading both files reports identical branch sizes. Our write-time print is 6 bytes short per branch in the streamed-`TBranch` twin (`src/xrdroot/pyroot/trees/sizes.py`, `streamed()`: ROOT 497/581/580, ours 491/575/574) and the tree header adds 253 where ROOT adds 219 (the streamed-`TTree` twin in `printing.py`). tree107 adds a third deficit (~80 on `ntrack`) from the in-memory basket accounting. `TBranch::GetTotalSize` also does not exist on the pyroot facade yet — a translated macro calling it fails with AttributeError.

```text
TTree::Print "Total"
   = skey (tree key Nbytes)
   + TTree::fTotBytes   (sum over branches, write-time basket state!)
   + length(TTree streamed)
per-branch "Total Size"
   = TBranch::fTotBytes (objlen+keylen per basket, write-time state!)
   + length(TBranch streamed, TBranch part only)
```
