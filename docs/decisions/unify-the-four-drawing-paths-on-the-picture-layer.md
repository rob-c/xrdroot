---
title: "Unify the four drawing paths on the Picture layer"
kind: "decision"
summary: "Landed on main: the _xrd seam (plot() draws ROOT's drawables, any backend) and Pad.picture()/plot(backend=). The other two rows were answered on main by its own painter interface and gui engine; the branch's implementations of them stayed on the branch."
tags: [architecture, plotting, picture, decision]
created: "2026-11-30T17:36:06.688Z"
updated: "2026-12-01T00:00:00.000Z"
---

Four drawing paths existed and only one of them was multi-backend. `xrdroot.plot` converts engine objects (`Histogram`, `Graph`, `Stack`…) to a `Picture` of layers rendered by **matplotlib, plotly, bokeh or text** — but it refused ROOT's own objects by type, a pad was hard-wired to matplotlib, the Qt layer rasterised that same matplotlib output, and a parallel hand-rolled conversion lived elsewhere. The decision: unify on the `Picture` layer, in four rows.

```mermaid
flowchart TB
    A["engine objects<br/>Histogram/Graph/Stack"] -->|"build.picture"| B["Picture<br/>(Steps, Mesh, Surface, Cloud)"]
    B --> C["matplotlib | plotly | bokeh | text"]
    D["ROOT objects<br/>TH1/TH2/TGraph/TF1"] -->|"_xrd, row 1<br/>build._engine"| A
    E["a live or saved pad<br/>Canvas/Pad/Primitive"] -->|"picture(), row 3"| B
```

## The rows, as they landed on main

1. **The `_xrd` seam — landed (`2884e02e`).** Every pyroot drawable already holds its engine object as `_xrd` (a `TH1D` holds a `Histogram`, a `TGraph2D` a `Graph2D`, a `TF1` a `Function`), so `plot/build.py` gained `_engine(obj) = getattr(obj, "_xrd", obj)` and the builder table dispatches on it — no registry, no plugin hook, `TGraph2D` joined `BUILDERS` through a `graph2d()` drawer that returns the engine's `Cloud` layer. `plot()` now takes ROOT drawables with every backend (`tests/test_plot_root_drawables.py`, 8 tests). The plan had guessed a `classname`-keyed registry with a plugin seam; `_xrd` was already in the codebase and needed nothing new.
2. **The pad pictures its data — landed (`c4375b8b`).** `Pad.picture()` maps the pad's data entries — `DATA`, now in `xrdroot.canvas`'s `__all__`: `Stack, MultiGraph, Histogram, Efficiency, Graph, Graph2D, ScatterPlot, Function` — to `xrdroot.plot.picture(obj, option)` in draw order; `Pad.plot(backend=...)`/`Canvas.plot(backend=...)` draw those pictures onto one figure of the named backend, chaining each render onto the last. With no backend the drawing is what it was — the byte-comparison canvas suite passes unchanged. The chrome (stats box, `COLZ` scale, frame axes) stays with the default drawing.
3. **The parallel conversion — main had answered it already.** The branch collapsed its `pyroot/painting.py` hand-rolled plotly layer onto the seam; main never took that module, because main had already chosen the painter interface (*drawing-goes-through-a-painter-interface-not-a-wrapper.md*: `THistPainter`/`TGraphPainter`/`TGraph2DPainter` route to the rasteriser, and no 362 delegating wrappers). What the row wanted — no second conversion, one option vocabulary — main gets from its painters plus row 1: the painters' option parsing is the one parse, and any backend can draw what they draw through the seam.
4. **Qt as a consumer — main had answered it too.** The branch's Qt layer (`pyroot/gui`, from the audit branch) kept the raster and added a plotly-interactive `QWebEngineView` mode. Main's answer is the recorded-widgets gui engine (`xrdroot/gui`: a layout tree drawn with Qt offscreen or HTML, PySide6 and plotly as dependencies, the pad's picture carried by a `QLabel` pixmap and a `data:` URL — *both-backends-carry-the-pad-picture*). Landing the branch's widget tree would have shadowed the recorded classes' names; it stays on the branch. The one idea of row 4 main has not got — plotly's page embedded for a `LEGO`/`SURF`/`ISO` to turn over — is a future row against `xrdroot.gui`, not a port.

## What the landing measured out first

Merging the whole branch taught the lesson before the cherry-picks did: of local main's 26 unpushed commits, `git cherry` showed 24 were pre-rebase shadows of work origin already had, evolved further; merging all 26 mixed stale hunks over the evolved fit stack and 85 tests went red (an extra NaN evaluation in `RooFit`'s value cache was the tell). The landing that pushed was origin/main plus exactly the rows whose subjects were still missing there.

PyFoam (the standalone TFoam package) is the one genuinely unpushed local-main commit; it is not part of this decision and stays local until its owner lands it.
