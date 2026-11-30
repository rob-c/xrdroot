---
title: "The negative-G2 walk rebuilds the seed's metric from the walked point"
kind: "gotcha"
summary: "NegativeG2LineSearch REBUILDS the seed metric from the walked point's fresh g2 (dcovar 1.0); keeping the pre-walk metric sends the first step along the wrong valley."
tags: [minuit2, pyminuit2, seed, negative-g2, mnseedgenerator]
created: "2026-11-30T20:40:17.020Z"
updated: "2026-11-30T20:40:17.020Z"
---
`NegativeG2LineSearch` ends by REBUILDING the seed's metric from the curvature the walk
ended with: `mat(i,i) = |g2(i)| > Eps ? 1/g2(i) : 1` with `dcovar = 1.0` — the walked
point's fresh g2, not the g2 the seed started with. A port that keeps the original
metric after the walk points the seed's first step along the valley the seed STARTED on,
overshoots by orders of magnitude, and the descent stalls in a side valley.

## What happens

For an exponential fit seeded at a flat fold, the walk moves the offending coordinate
until its curvature comes back positive; the curvature there is orders different from
the one at the start. The seed metric decides the first Newton step's direction and
length, so a stale metric sends the descent the wrong way entirely. ROOT's own trace
walks to the same point but then descends somewhere completely different.

## What to do

After the walk's rounds (up to `2n`, the scan restarting from the first coordinate each
time a coordinate was walked), rebuild `diag(1/g2_fresh)` with `dcovar = 1.0`, and mark
the error `MnNotPosDef` when the EDM it gives is negative — which `MinimumError` still
counts as a valid error object, only not a positive-definite one.
