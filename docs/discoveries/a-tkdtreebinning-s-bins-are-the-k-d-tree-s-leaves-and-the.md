---
title: "A TKDTreeBinning's bins are the k-d tree's leaves, and the bucket is size//bins"
kind: "discovery"
summary: "TKDTreeBinning's bin count comes from the tree, not the request: the bucket is `size // bins` (ROOT's `remainingData` is a Bool_t), so 50 points into 7 bins give 8 leaves."
tags: [pyroot, tkdtree, parity, hist]
created: "2026-12-08T20:19:13.213Z"
updated: "2026-12-08T20:19:13.213Z"
---
ROOT's `TKDTreeBinning` builds a `TKDTree` over the data and takes its terminal nodes as bins, so `GetNBins()` is the tree's leaf count and can exceed the number asked for. The numbers are only reproducible if three pieces of ROOT's own arithmetic are ported: the bucket size, the row-by-row split sizes, and the claim that a leaf's edge is the split value of the nearest ancestor that cut that dimension (not the extent of its points).

## What the source says

- `SetNBins` declares `Bool_t remainingData = fDataSize % fNBins`, so any remainder counts as 1 and the bucket becomes `fDataSize / fNBins` exactly. 400 points into 32 bins is a bucket of 12 and **34** leaves, not 18.
- `TKDTree::Build` sizes each node's children from the node's point count and its row against `fRowT0` (the last row holding a full power of two leaves); it splits at the `left_count`-th order statistic along the node's widest dimension.
- `MakeBoundaries` gives a leaf the data's extremes for the dimensions no ancestor cut, so neighbouring bins share an edge *exactly* - which is why a `TH2Poly` built from them has no gaps.
- `GetNPointsNode` reports a full bucket for every terminal but the last, which holds `size % bucket` (or a bucket if that is 0).
- A single leaf (`size <= bucket`) is ROOT's own uninitialised memory: the oracle answers edges of 0.0 and a density of `DBL_MAX`. xrdroot answers the data's extremes instead; do not chase ROOT there.
- A box with no volume divides anyway, so `GetBinDensity` is `inf` rather than 0, and that bin wins `GetBinMaxDensity`.
- `GetBinMinDensity`/`GetBinMaxDensity` return a **bin index**, not a density; once the bins are sorted they answer 0 and `nbins-1` without searching.

```mermaid
flowchart LR
  A["points, size x dim"] --> B["bucket = size // bins"]
  B --> C["TKDTree::Build<br/>children per (count, row vs fRowT0),<br/>cut at the widest dim's order statistic"]
  C --> D["terminal nodes, in heap order<br/>= the bins"]
  D --> E["MakeBoundaries: nearest ancestor's cut<br/>or the data's extreme"]
  D --> F["GetNPointsNode: a bucket each,<br/>the last leaf takes the remainder"]
  E --> G["GetBinDensity, GetBinMin/MaxDensity"]
  F --> G
```

## How to check a port

`math/kdTreeBinning.C` prints four numbers that pin all of it - before sorting `13` and `29` for its 10 000-point sample, after `SortBinsByDensity` `0` and `49`. `tools/tutorials run --only math/kdTreeBinning.C` compares them against the oracle.
