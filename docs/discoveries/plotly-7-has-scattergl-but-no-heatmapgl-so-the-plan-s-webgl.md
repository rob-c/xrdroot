---
title: "Plotly 7 has Scattergl but no Heatmapgl, so the plan's WebGL bullet is half-buildable"
kind: "discovery"
summary: "Plotly 7.1.0 ships Scattergl but removed Heatmapgl, so the rendering plan's webgl bullet is half-buildable: points switch trace, grids keep their ordinary heatmap — tested and documented as such."
tags: [plotly, webgl, scattergl, heatmapgl, rendering, plot, withplotly]
created: "2026-11-30T23:12:19.870Z"
updated: "2026-11-30T23:12:19.870Z"
---
The rendering plan's WebGL bullet says "`scattergl`/`heatmapgl` keep 10⁶-point graphs live". Half of that is implementable: plotly 7.1.0 exposes **`Scattergl`** (and `Scatterpolargl`) only — `go.Heatmapgl` is gone, removed upstream with plotly.js 3's regl traces. So `webgl=True` in `plot()` now draws Points layers as `go.Scattergl` (error bars and hovertemplates carry over — probed against 7.1.0), while a grid keeps its ordinary `go.Heatmap`, and `withplotly.render`'s docstring and `plot/api.py` say exactly why. Anyone re-reading the plan should treat `heatmapgl` as a trace that existed when the plan was written and no longer does, not as pending work.

```text
python -c "import plotly.graph_objects as go; print([n for n in dir(go) if n.lower().endswith('gl')])"
    → ['Scattergl', 'Scatterpolargl', ...]   # plotly 7.1.0: no Heatmapgl
go.Scattergl(x=..., error_x={...}, hovertemplate=...)  # works
go.Heatmapgl(z=...)                                     # AttributeError
```

## Where the keyword lives

`webgl` is not a `Frame` or `Look` word, so it rides in `Picture.native` — but it must not reach `trace.update(picture.native)` (plotly rejects unknown trace kwargs), so `withplotly.render` strips it into a `gl` flag before dispatching layers through `_traces(layer, frame, gl)`, and only `Points` switches constructor. A grid asked for webgl falls through to its ordinary trace on purpose; that is the tested, documented behaviour, not an oversight.
