---
title: "A TH2Poly bin is a list of contours, and AddBin wants graphs"
kind: "discovery"
summary: "TH2Poly polygons are at _xrd_bins.polygons[bin-1] as a list of (xs, ys) contours; AddBin needs TGraph objects and find() returns -5 for a point in no bin."
tags: [th2poly, profile2poly, hists, polygons, shape]
created: "2026-11-30T10:18:34.044Z"
updated: "2026-11-30T10:18:34.044Z"
---
A `TH2Poly` bin's polygons live at `self._xrd_bins.polygons[bin - 1]`, and each element is a **list of contours**, each contour a `(xs, ys)` pair of coordinate lists: `[[([0.0, 5.0, 5.0, 0.0], [0.0, 0.0, 5.0, 5.0])]]`. `AddBin` takes `TGraph` objects, not coordinates, so a test builds `R.TGraph(4, xs, ys)` — passing plain numbers raises `AttributeError: 'int' object has no attribute 'GetX'`.

```bash
PYTHONPATH=$PWD/src python -c "
import xrdroot.pyroot as R
h = R.TProfile2Poly('p', 't', 0.0, 10.0, 0.0, 10.0)
h.AddBin(R.TGraph(4, [0.0, 5.0, 5.0, 0.0], [0.0, 0.0, 5.0, 5.0]))
print(type(h._xrd_bins).__name__, len(h._xrd_bins.polygons))
print(h._xrd_bins.polygons[0])
print(h._xrd_bins.find(2.0, 2.0), h._xrd_bins.find(7.0, 7.0))
"
# PolyBins 1
# [[([0.0, 5.0, 5.0, 0.0], [0.0, 0.0, 5.0, 5.0])]]
# 1 -5
```

```mermaid
flowchart LR
    A["TProfile2Poly._xrd_bins, a PolyBins"] --> B["polygons[bin-1]"]
    B --> C["list of contours"]
    C --> D["one contour = (xs, ys)"]
    D --> E["IsInsideBin: crossing count over every contour"]
    E --> F["counted from 0, unlike the bin numbers"]
```

## The two traps

`AddBin(*coords)` fails: its arguments are graphs (`_points` calls `g.GetX()`). And `find(x, y)` returns **-5** for a point inside the axes but in no bin, so a test that asserts "outside a polygon means bin 0" is asserting the wrong number.

## What `IsInsideBin` has to do

`TH2Poly` keeps one *or more* contours per bin, so membership is "inside any of them", each tested by the crossing count; ROOT counts its argument **from 0**, as the index into its list of bins, where every other bin number of a `TH2Poly` is counted from 1: bin 1 is `IsInsideBin(0, x, y)`. One past the last answers `False` here, where ROOT reads past its list. Landed at `32cd50ee` with the contour helper `_crosses(contour, x, y)` at module level in `src/xrdroot/pyroot/th2poly.py`.
