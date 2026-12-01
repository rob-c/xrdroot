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
3. **One conversion, every renderer — landed on the painter (`a57839c1`).** The branch collapsed its `pyroot/painting.py` hand-rolled plotly layer onto the seam; main never took that module, because main had already chosen the painter interface (*drawing-goes-through-a-painter-interface-not-a-wrapper.md*). What the row wanted is now the painter's own ability: `THistPainter.paint(pad, primitive, option, backend=...)` pictures the primitive's engine object — the same `xrdroot.plot.picture` every backend draws — and renders it by whichever backend is named, so the painter is one conversion and not one renderer. Without a backend the drawing is exactly what it was.
4. **The turning page — landed against the gui engine (`87e2dacf`, `7c7ba575`, `27c143c3`).** The branch's Qt widget tree stays on the branch; the idea did not. `gui/pads.py` reads what a pad drew — `LEGO`, `SURF`, `ISO` are the options the canvas skips on its flat axes — and builds the pad's data as plotly's page. The HTML backend embeds that page where it embedded the flat shadow of a deep pad; the live `CanvasWindow` gains `SetRendering("raster"|"interactive"|"auto")` — the raster untouched as the default, the turning page in Qt's web engine, auto picking it exactly when the pad's data is deep. PySide6 and plotly are dependencies on main, so only the web engine is asked for by name and refused in a sentence where the install lacks it.

## What the landing measured out first

Merging the whole branch taught the lesson before the cherry-picks did: of local main's 26 unpushed commits, `git cherry` showed 24 were pre-rebase shadows of work origin already had, evolved further; merging all 26 mixed stale hunks over the evolved fit stack and 85 tests went red (an extra NaN evaluation in `RooFit`'s value cache was the tell). The landing that pushed was origin/main plus exactly the rows whose subjects were still missing there.

PyFoam (the standalone TFoam package) is the one genuinely unpushed local-main commit; it is not part of this decision and stays local until its owner lands it.
