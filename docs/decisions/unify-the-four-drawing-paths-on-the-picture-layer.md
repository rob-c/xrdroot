---
title: "Unify the four drawing paths on the Picture layer"
kind: "decision"
summary: "Unify on the Picture layer: register ROOT objects with plot.build (via classname, filled from pyroot), route canvas.Pad through the same backends, and make Qt a consumer with a plotly-interactive mode."
tags: [architecture, plotting, plotly, qt, gui, picture]
created: "2026-11-30T17:36:06.688Z"
updated: "2026-11-30T17:36:06.688Z"
---
Four drawing paths exist and only one of them is multi-backend. `xrdroot.plot` converts engine objects (`Histogram`, `Graph`, `Stack`…) to a `Picture` of layers (`Steps`, `Mesh`, `Surface`, `Contour`, `Cloud`) rendered by **matplotlib, plotly, bokeh or text** (`plot/backends/__init__.py:23`). `xrdroot.canvas` (`canvas/model.py:259`) converts a saved or live pad's `Canvas/Pad/Primitive` and is **hard-wired to matplotlib**. `pyroot/gui/canvas.py:35` rasterises that same matplotlib output to RGBA for `QPainter`. And `pyroot/painting.py` hand-rolls a **fifth** conversion — ROOT objects straight to plotly traces through `_MAKERS` — because `plot/build.py:51` refuses ROOT objects by type.

```mermaid
flowchart TB
    A["engine objects<br/>Histogram/Graph/Stack"] -->|"build.picture"| B["Picture<br/>(Steps, Mesh, Surface, Cloud)"]
    B --> C["matplotlib | plotly | bokeh | text"]
    D["ROOT objects<br/>TH1/TH2/TGraph/TF1"] -->|"painting.py _MAKERS<br/>(hand-rolled)"| E["plotly only"]
    F["a live or saved pad<br/>Canvas/Pad/Primitive"] -->|"canvas/model.py plot()"| G["matplotlib only"]
    G --> H["Qt canvas raster<br/>rgba_of → QPainter"]
```

## The unification: one seam, at `Picture`

1. **Register ROOT objects with `plot.build`'s builder table** (keyed on the `classname` attribute every pyroot class already carries, filled from `pyroot` through the plugin hook so the `graphics` component never imports above itself). Then `plot()` accepts `TH1D` and `painting.py::_MAKERS` — five makers and ~90 lines — collapses to `build.picture(obj, option)` rendered by whichever backend is asked for. Bokeh and text get ROOT objects for free.
2. **Give `canvas.Pad` a `picture()`** that maps its primitives (they already carry their draw options) to the same layers, and make `Pad.plot(backend=...)`/`save()` route through `plot.backends`. Matplotlib stays the default so the byte-comparison suite does not move by a pixel.
3. **Qt becomes a consumer, not a parallel pipeline**: the raster path keeps `rgba_of` exactly, but the pad's `LEGO`/`SURF`/`ISO` options (or an explicit switch) choose the plotly backend and embed the figure with `QWebEngineView`, so a 3-D histogram rotates in a real window.
4. **One option vocabulary**: `plot/request.py` already parses `HIST`, `COLZ`, `CONT`, `SAME`, `LEGO`, `SURF`, `ISO`; `painting.py` re-implements a substring subset. After the seam, the options parse once and every backend honours the same parse.

The precedent is `geom.paint`, already registered `exact` in the component contract — a lower component handing a drawing to `graphics` through a narrow seam.
