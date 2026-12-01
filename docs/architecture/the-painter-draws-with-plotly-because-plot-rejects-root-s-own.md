---
title: "The painter draws with plotly, because plot() rejects ROOT's own histogram objects"
kind: "architecture"
summary: "painting.py draws ROOT objects with plotly through a class-prefix dispatch table because plot() rejects ROOT's own histograms; plotly and SciPy are imported lazily with their own pip-install refusals."
tags: [painting, plotly, tmva, geometry, api-coverage]
created: "2026-11-30T14:41:32.756Z"
updated: "2026-11-30T14:41:32.756Z"
---
`src/xrdroot/pyroot/painting.py` draws ROOT objects with **plotly**: `painter_figure(obj, option="", backend="plotly", **style)` dispatches on the class-name prefix through `_MAKERS` — `TH1`/`TProfile` → a stepped `Scatter`, `TH2`/`TProfile2` → `Heatmap` (or `Contour` for `"CONT"`), `TGraph2D` → `Mesh3d` from its own `TGraphDelaunay` triangulation, `TGraph` → marks with `error_x`/`error_y`, `TF1` → a 400-point sample. `TPadPainter(backend="plotly").Figure(obj)` and `.SaveAs(obj, "x.html")` are the macro-facing spellings; `THistPainter`/`TGraphPainter`/`TGraph2DPainter` delegate to the same function.

```mermaid
flowchart LR
    A["ROOT object"] --> B["painter_figure"]
    B --> C["_MAKERS by class prefix"]
    C --> D["plotly figure<br/>or SaveAs HTML"]
```

## The trap that decides the design

`xrdroot.plot.plot(obj, backend="plotly")` does **not** accept this kit's `TH1D`: `plot/build.py` raises `TypeError: a TH1D is not something plot() draws`, because it takes the plot component's own binned model, not ROOT's objects. The painter therefore builds figures directly with `plotly.graph_objects` and keeps one dispatch table, rather than routing ROOT objects through `plot()`.

## Two smaller rules

`_go()` and `_spatial()` import plotly and SciPy lazily and refuse with the `pip install` that fixes them — `xrdroot.library` only covers pandas/awkward/pyarrow/polars, so a new optional import needs its own sentence. And `cppstd`'s `_Template._general` now drops exactly one trailing argument **only** for the associative containers (`_WITH_COMPARATOR`: map, multimap, set, multiset, unordered_*), which is what makes `map<TString,int,TFormulaParamOrder>` resolve while `vector<int,int>` stays refused.

## State at abfaaf69

The three chunks (TMVA and ML, Geometry, Histogram and painting) read zero missing in `python -m tools.tutorials api-coverage`; the new modules are exercised by doctests and probes only, so their 100 % branch coverage and 16 `ruff` line-length errors are the next row.
