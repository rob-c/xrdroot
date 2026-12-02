---
title: "ROOT grows a branch of objects' basket size while filling"
kind: "discovery"
summary: "ROOT's fill grows a branch of objects' fBasketSize (tree201: asked 32000, ends at 963584/6461952/2695168 with 660/5422/2171 baskets; ours stays flat 32000 with 758/6250/2500). Print and the live record's length ride on the growth law."
tags: [tbranch, basketsize, tree201, fill, live-record, print]
created: "2026-12-02T09:05:23.810Z"
updated: "2026-12-02T09:05:23.810Z"
---
ROOT's fill of a branch of whole objects - a histogram in a `TBranchElement`,
a class's object in a `TBranchObject` - GROWS the branch's `fBasketSize` as it
fills, where this writer keeps the size it was given. `tree201_histograms.C`
asks 32000 for all three branches; ROOT's own session ends at `fBasketSize`
963584, 6461952 and 2695168, with 660/5422/2171 baskets to our writer's
758/6250/2500 at a flat 32000. The entries are identical either way - the file
comparison walks the columns, not the basket layout - but `TTree::Print` says
the basket count and size out loud, and the before-Write record's length rides
on the open basket's size too.

## Where the record shows it

The oracle's AutoSave record of the real tree201 fill
(`probes-i22/t201asv.root`, 8.6 MB - the open baskets inline) is the ground
truth for the live streamer: the header pin decomposes exactly as
`skey(39) + fTotBytes(283802332) + record(8656654) = 292459025`. With our
writer's flat-32000 boundaries the same stream gives 309303 bytes, because the
open baskets hold far fewer entries than ROOT's grown ones do.

```text
branch     asked   ROOT's fBasketSize at Print   ROOT's baskets   ours (flat 32000)
hpx        32000   963584                       660              758
hpxpy      32000   6461952                      5422             6250
hprof      32000   2695168                      2171             2500
```

## What is still to measure

The growth law itself is not yet read off `TBranchElement`/`TBranch`'s fill:
the grown sizes are not clean multiples of the asked one (32000 x 30.11,
x 201.9, x 84.2), so the law is a function of the entry sizes the branch sees,
most plausibly the resize in `TBranch::FillImpl` when an entry does not fit.
The next bounded piece: read the law from source, verify it on the three
branches' values and the basket boundaries, then make the writer's element and
object columns grow the same way - the printed Baskets, Basket Size, the
columns and the header all follow it.
