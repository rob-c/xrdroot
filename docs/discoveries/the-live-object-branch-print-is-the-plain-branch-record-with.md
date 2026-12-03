---
title: "A branch of objects' live print is the plain branch record"
kind: "discovery"
summary: "A branch of objects' live Print: GetTotalSize streams it as a plain TBranch (no wrapper or class name); fEntryOffsetLen starts at 1000 and each flush re-assigns it; the open basket's offset table has no end slot."
tags: [tbranch, gettotalsize, tree-print, clonesarray, entryoffsetlen, live-streamer]
created: "2026-12-01T21:16:12.116Z"
updated: "2026-12-01T21:16:12.116Z"
---
A tree of whole objects (`TBranchObject`) prints the same live totals as a
tree of numbers once three of its shapes are known: ROOT's own AutoSave record
of `tree123_clonesarray.C` (written mid-fill with the open basket inline) is
byte-identical to ours except the fields the harness masks.

## GetTotalSize streams a plain TBranch, whatever the branch is

`TBranch::GetTotalSize` (TBranch.cxx:2200) does
`const_cast<TBranch *>(this)->TBranch::Streamer(b)` — the base-class streamer
called *non*-virtually, so a `TBranchObject`'s column excludes the
`TBranchObject` wrapper record and the `fClassName` string: the comment says
it "intentionally only store the TBranch part and thus slightly
under-estimate". A branch of objects' column is therefore the inner `TBranch`
record alone, with its `TLeafObject` and open basket riding inline.

## The entry-offset table's size follows WriteBasketImpl's two clauses

`fEntryOffsetLen` starts at 1000 and is re-assigned at every basket *flush*
(TBranch.cxx:3225): shrunk to `4*nevbuf` when the flushed basket held fewer
entries than the table had room for (`nevbuf < 3` → 10), or grown to
`2*nevbuf` when it overran. `tree123` ends its live session at 404 — the
95th basket's 101 entries — while the written file ends at 188, because the
final Write flushes the 47-entry open basket afterwards.

```text
initial 1000 ──flush(nevbuf 106)──▶ 424 ──flush(106)──▶ 424 … ──flush(101)──▶ 404 (live)
                                      … final Write flushes 47 entries ──▶ 188 (file)
```

## The live offset table has no end slot; the file's has one

The open basket streamed into the record carries `[count = nevbuf][nevbuf
starts]` — the end-of-last-entry slot is *appended when the basket is written
to file*, giving `[count = nevbuf+1][starts][end]`. Reading a written basket
back through `Basket.parsed` therefore yields one trailing 0 more than the
live table: strip it (`offsets[:nevbuf]`) when describing the open basket.

## The inner key copy claims different lengths by branch kind

The header-only key copy at the head of a basket's buffer writes keylen 29
for a branch of numbers (every name length probed), but the *file* key's own
length — `63 + len(branch) + len(tree)` — for a branch of objects.
