---
title: "The _xrd seam unified the four drawing paths in four rows"
kind: "discovery"
summary: "The four drawing paths unified through _xrd: plot() takes ROOT drawables, painting collapsed to it, Pad.picture() opened the canvas to every backend with matplotlib pixels unchanged, and Qt gained the plotly-interactive mode."
tags: [plotting, picture, plotly, qt, unification, gui]
created: "2026-11-30T19:21:16.745Z"
updated: "2026-11-30T19:21:16.745Z"
---
Every pyroot drawable already holds its engine object as `_xrd` — a `TH1D` holds a `Histogram`, a `TGraph2D` a `Graph2D`, a `TF1` a `Function` — so unifying the drawing paths needed no registry at all: `plot/build.py::_engine(obj)` is `getattr(obj, "_xrd", obj)` and the existing builder table dispatches on it. A hand-rolled ROOT→plotly layer (painting.py's `_MAKERS`, five makers, 1025 statements) collapsed to `plot()` (419), and the tests it took with it each named a place where the engine was right and the hand-rolled figure was wrong:

- A TH1 drawn `"HIST"` is a stepped outline (`line.shape == "hv"`), not filled to zero — ROOT's HIST draws no fill.
- A graph drawn `"ALP"` is two traces — a line and its markers under one legend name — not one `lines+markers` trace. `AL` is the line alone, `P` the points alone.
- A `TGraph2D` is `scatter3d` (the engine's `Cloud` layer); a mesh3d made from its triangulation is a choice, not a truth.
- `TGraph2DPainter.Draw`'s default option is `"P"` — the engine refuses `SURF` for a graph, and the painter must not ask for it.

The pad side: `Pad.picture()` maps only the entries that are data — `DATA` (now in `xrdroot.canvas`'s `__all__`: Stack, MultiGraph, Histogram, Efficiency, Graph, Graph2D, ScatterPlot, Function) — each with the option it was drawn with; `Pad.plot(backend=...)` draws those pictures through `plot.api.draw_picture` onto one figure, chaining each picture's render target onto the last. With no backend the matplotlib drawing is untouched, and the byte-comparison suite (all 421 `tests/test_canvas*.py`) proves it.

```text
TH1D --_xrd--> Histogram --build.picture--> Picture --backends--> matplotlib | plotly | bokeh | text
TGraph2D --_xrd--> Graph2D ------------------------------------------------^
pad.primitives --Pad.picture() (DATA entries only)--> [Picture] --Pad.plot(backend=)--> one figure
Qt widget: SetRendering('raster'|'interactive'|'auto')  -> rgba_of QImage (unchanged)  |  to_html -> QWebEngineView
```

## What a Qt widget does with a backend that is not matplotlib

On the branch where `pyroot/gui` lives (`docs/audit-2026-11-29`), `TCanvasWidget.SetRendering("raster"|"interactive"|"auto")` chooses before `MapWindow`: the raster path (`rgba_of` → matplotlib Agg → `QImage`) is byte-identical to before; `interactive` embeds the pad's data as plotly HTML in a `QWebEngineView` — `plotly.io.to_html(figure, include_plotlyjs=True)` so the page carries plotly and needs no network; `auto` asks a new `deep_options(pad)` whether a `LEGO`/`SURF`/`ISO` option was drawn, which is the drawing the flat raster cannot show. `backend.webengine()` is the one import site, written out per binding as `_import_qt` is, because the component contract checks every import and a name composed at run time is a site nobody can check; `plotly` had to join pyroot's optional imports in the component table for the `to_html`. A mapped window refuses a rendering change in a full sentence (the widget was made as one mode); a binding without the web engine falls back to the raster rather than a blank window.

## The merge owes one row

`interactive_html` on the gui branch scans `model(pad).primitives` with `not isinstance(entry, Primitive)` because it predates `DATA`; when gui ports to a branch with `Pad.picture()`, it should call that public method instead. Recorded in the decision doc as the only row the merge still owes.

Commits: `0ae47725` (the seam), `7fa2a0ae` (painting collapses), `4c1c498a` (Pad.picture/plot(backend)), `e0deeddd` on `docs/audit-2026-11-29` (Qt interactive), `d8138e4d` (the decision doc updated with what landed). The 19 failures in `test_pyroot_roostats_plots.py`/`test_roofit_pdfplot_*.py` are pre-existing: verified by running the same three files at the base commit `6deb1950` in a throwaway worktree — 19 failed there too.
