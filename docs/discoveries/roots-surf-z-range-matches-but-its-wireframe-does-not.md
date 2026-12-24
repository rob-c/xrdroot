---
title: "ROOT's surf z range already matches; its wireframe does not"
kind: "discovery"
summary: "ROOT's z auto-range for surf already matches pycanvas's; rs401d's pad-3 gap is ROOT drawing a 40x40 surface as a wireframe quad mesh against our filled ribbon, not a data difference."
tags: [pycanvas, surf, th2, z-range, rs401d, rendering, roofit]
created: "2026-12-24T12:58:25.339Z"
updated: "2026-12-24T12:58:25.339Z"
---
ROOT's z auto-range for a 3-D histogram matches pycanvas's already; the remaining pad-3 difference in `rs401d_FeldmanCousins.py` is the surface *style* — ROOT draws a 40×40 `surf` as a dense wireframe whose quads reach the axis bottom, we draw a smooth ribbon — so a constant field lands mid-box on our side and at the top of a `[0, 1.1×max]` axis on ROOT's, purely because ROOT's field carries floating-point noise that ours lacks.

## The three oracle measurements that pin the rule

A fresh oracle run of the tutorial (patched only to dump and re-draw) reports its own
`hhh` as a `TH2F` with 40×40 bins, `GetMinimum()` = 1.2096279533579946e-10 and
`GetMaximum()` = 6.349546310957521e-08. That maximum is the value xrdroot computes for every
single bin, to all 17 digits, so the physics agrees; ROOT's bins differ from one another only
by floating-point noise of order 1e-10 against a 6.35e-8 field.

| contents | ROOT's painted z axis | `pycanvas.legoplot._reach` |
|---|---|---|
| every bin 6.3495e-08 (min == max) | degenerate, expanded about the value | same ±50 % expansion |
| every bin 6.3495e-08, one bin 0 | `[0, 1.1×max]` | `[0, 1.1×max]`, the same rule |
| the real grid (min 1.21e-10, max 6.35e-8) | `[0, ~1.1×max]` | the same |

`_linear_range` widens by `TOP_MARGIN` and clamps to zero when the minimum is within one margin of
it, which is ROOT's `TableInit` behaviour; `_reach` then expands a degenerate `min == max` by ±50 %.
All three cases therefore already agree, and no change is needed to the range code.

## What actually differs, and why it is not worth chasing

ROOT's `surf` on a 40×40 histogram draws each cell's quadrilateral boundary, so a nearly constant
surface at the top of a `[0, 1.1×max]` axis renders as ~1600 near-vertical strokes down to the base
— the "comb" in the oracle's cached `3.png` (34668 bytes, reproduced identically by a fresh oracle
run). xrdroot fills the surface as a shaded ribbon, so the same data renders as a flat plane.
Matching the comb means drawing the grid's wireframe, which is a renderer feature, not a data
question, and the two pictures cannot converge through the bin contents.

```mermaid
flowchart TD
    data[same physics:<br/>max 6.349546310957521e-08 on both sides] --> ours[ours: all 1600 bins identical]
    data --> rooth[ROOT: bins differ by ~1e-10 noise]
    ours --> mid[z range degenerate -> mid-box plane]
    rooth --> top[z range 0..1.1max -> plane at the top]
    mid --> fill[we fill the surface: a smooth ribbon]
    top --> wire[ROOT draws quad wireframe: the comb]
```
