---
title: "The writer streams ROOT 6.40's TTree and TBranch versions, which is what makes the bytes the same"
kind: "decision"
summary: "TREE_VERSION is 20 and BRANCH_VERSION 13 now: ROOT 6.40's records carry fIOFeatures, and writing them is what makes a written tree's bytes - and a compressed file's size - ROOT's own."
tags: [streamer-versions, record-bytes, autosave, fiofeatures, tree202]
created: "2026-12-06T13:40:00.000Z"
updated: "2026-12-06T13:40:00.000Z"
---
The writer streams `TTree` at version 20 and `TBranch` at 13, with ROOT 6.40's `fIOFeatures`
record in each, and `TAttMarker` at 3 - the versions ROOT 6.40.04 writes. The older decision
"the writer keeps older streamer versions" is reversed: keeping version 19 and 12 left a
written tree's record 22 bytes shorter than ROOT's and its streamer info 1870 bytes shorter,
and `io/tree/tree202_benchmarks.C` prints the file size it wrote, so the two could never
agree.

## What changed, and what it buys

`wmeasure.ROOT_VERSIONS` and `Measuring.features()` had been the only place ROOT's versions
were streamed, for `TTree::Print`'s benefit. Now `WBuffer.features()` writes the same bytes
for every record, `TREE_VERSION`/`BRANCH_VERSION`/`MARKER_VERSION` are ROOT's, and
`winfo.INFOS` describes what those records are: `TTree` 20 (33 elements, `fIOFeatures` after
`fClusterSize`), `TBranch` 13 (22, `fIOFeatures` after `fEntryNumber`), `TBranchElement` 10
on a `TBranch` base of 13, `TNtuple`/`TNtupleD` on a `TTree` base of 20, and `TAttMarker` 3
wherever one is a base. `ROOT::TIOFeatures` 1 joins the table.

Measured on the oracle's own `billt.C` file - a `TH1F` branch, 10000 entries, 64000 a
basket, uncompressed - the tree's record is now 12032 bytes at the first autoflush and
12104 at the write, the streamer info record 22985, and the file 45443112 bytes: ROOT's
numbers, record for record.

## The streamer record says what ROOT says

Byte-for-byte equality of a *compressed* file needs more than the version words, and the
oracle's `StreamerInfo` record was diffed against ours entry by entry to find it: the three
`TLeaf` titles ROOT 6.40 spells otherwise, `TArrayF`/`TArray`/`TArrayD` described beside a
tree's branch element and not beside a histogram key, the two `TTree` streamer rules in a
`listOfRules` list, `TStreamerInfo` at version 10 with `fBits` 0x00010000, and the classes
listed in the order ROOT's class map grows - a tree's baskets before the tree's own record.
`writer._closure` walks one seed's closure before the next for that last reason.

## The filling arithmetic the byte counts also needed

`billw1` in the same tutorial prints a size that was a few hundred bytes off whatever the
version words said: every compressed `TH1F` record carried statistics doubles that differed
from ROOT's in their last bits, so the compressed sizes differed too. That was a fill's
arithmetic, not a layout: `TH1::FillRandom` integrates the function over every bin of the
histogram's axis, and ROOT's own build on an arm64 Mac fuses both the edge
`fXmin + (bin-1)*width` and every Horner step of Cephes's error function, one rounding each.
Those two are fused here now too, where this machine's clang fuses (`xrdroot.cppstd.contraction`,
as a fill's `+= w*x*x` already was), and the fifty thousand `gaus` draws at seed 1 leave
ROOT's own `fTsumwx` and `GetStdDev` to the last bit. `io/tree/tree202_benchmarks.C` is PASS.

## What is still not ROOT's

The streamer record lists the same classes with the same fields, but not in ROOT's order for a
tree holding a `TH1F`, and three element titles it spells in lower case; a compressed
`StreamerInfo` record is therefore 7022 bytes where ROOT's is 7039.

The key list and free list a file closes with are appended rather than written into the gap an
earlier `AutoSave` cycle left, where ROOT's first fit puts them. `GetBytesWritten` is ROOT's
either way - both are written after the last `Write` has been counted - but a file saved four
times over is 272 bytes longer on disk than ROOT's. The tree's own records, and the four-byte
markers ROOT writes over each cycle it lets go, land where ROOT's do.
