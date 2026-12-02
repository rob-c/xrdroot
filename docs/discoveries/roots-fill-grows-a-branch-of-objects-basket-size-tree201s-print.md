---
title: "ROOT grows a branch of objects' basket size while filling"
kind: "discovery"
summary: "Basket growth is ROOT's first autoflush: at 30 MB compressed OptimizeBaskets resizes each branch to its share of the tree (32000 to 963584/6461952/2695168 exactly). Emulated in the writer; tree201 rides on the known seventh-digit drift."
tags: [tbranch, basketsize, tree201, autoflush, optimizebaskets, fill, live-record, print]
created: "2026-12-02T09:05:23.810Z"
updated: "2026-12-02T09:47:36.710Z"
---
ROOT's fill of a branch of whole objects - a histogram in a `TBranchElement`,
a class's object in a `TBranchObject` - GROWS the branch's `fBasketSize` at the
tree's FIRST AUTOFUSH, and the whole law is now read from ROOT 6.40 source and
verified exactly on the tree201 shape. `tree201_histograms.C` asks 32000 for
all three branches; ROOT's session ends at `fBasketSize` 963584, 6461952 and
2695168, with 660/5422/2171 baskets.

## The whole mechanism, as measured

The trigger is `TTree::Fill`'s own check, once the tree's written baskets take
more than thirty megabytes compressed (`fAutoFlush = -30000000`, the default):
every open basket goes out, `OptimizeBaskets` sizes each branch's baskets
again, and `fAutoFlush` is set to the entry count - so the tree counts entries
rather than bytes from there on. The oracle probe (25000 fills of the tree201
shape) shows it as one jump at entry 21676: sizes 32000 to 963584/6461952/
2695168 in a single fill, `fAutoSave` set beside it (21676 and 21676 in the
record), and both are written in the tree's record.

```text
TTree::Fill at end of entry e:  zipBytes > 30 MB, first time
  -> FlushBasketsImpl: every branch's open basket closes AT entry e
  -> OptimizeBaskets:
       aveSize     = tree fTotBytes / number of leaves
       pass 1      = sum over branches of min(oldBsize * tot / aveSize, 256000)
       memFactor   = min(100, treeTotBytes / pass1)
       per branch: size = int(min(oldBsize * tot / aveSize * memFactor,
                                  256000 * memFactor))
                    + branch entries * 8        (its entries a table finds)
                    rounded up to 512; never below one entry, 512*memFactor
                    or 8; over ten megabytes it takes the scaled ceiling
  -> fAutoFlush = fAutoSave = e
```

Verified exactly: with the probe's own totals (20858235, 166043579, 66582200
bytes) at 21674 entries the law gives 963584, 6461952 and 2695168 - the
oracle's numbers to the byte. The 512-rounding is wide enough that the grown
sizes stay the same for entry counts a few apart (21668 and 21676 both round
to the same three sizes).

## What the writer now does

`xrdroot.wtree` emulates all of it: `_sized_for` is the law (with the
`TTree::OptimizeBaskets` pass order), `_halved_at` plans a batch's baskets and
their compressed costs to find the crossing entry BEFORE feeding - a batch fed
whole would carry columns past the crossing first - and `_take` pours to the
crossing and then onwards, so every column's open basket closes at the entry
ROOT's would. `SetAutoFlush` with a negative count (ROOT's byte target) reaches
the writer through the store. Only the FIRST autoflush is emulated; the later
ones, every `fAutoFlush` entries, flush without resizing.

## What still separates tree201 from the oracle

Our written bytes differ from the oracle's at the seventh digit - the
histogram moment sums' known drift - so the compressed sizes differ by a few
bytes per basket, and the crossing lands at entry 21668 instead of 21676. The
grown sizes still match (the rounding absorbs it), hpx's column prints exactly
(660 baskets, 24065795, 963584), and hpxpy/hprof differ only in their basket
counts (5420/2170 against 5422/2171) and the header (292458669 against
292459025). Close the seventh-digit drift in the fill's arithmetic and the
crossing, the counts and the header all follow. Our compression is verified
byte-identical to ROOT's given the same input, so nothing else stands between.
