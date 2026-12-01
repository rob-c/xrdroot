---
title: "Adding a draw option touches three parser gates and every backend"
kind: "instruction"
summary: "A new draw option needs SPELLINGS, the kind's allowed set, the painter ORDER and one dispatch entry in every backend — miss the allowed set and the refusal blames the wrong thing."
tags: [plot, options, layers, backends, delaunay, tri]
created: "2026-11-30T16:46:28.049Z"
updated: "2026-11-30T16:46:28.049Z"
---
Adding a draw option that needs a new layer means four independent edits, and the option parser has three gates of its own: a spelling must be in `SPELLINGS`, in the kind's allowed set (`_HIST2` for a two-dimensional histogram), and in the painter `ORDER` in `plot/grid.py`. Miss the allowed set and the refusal is misleading — `option 'TRI' does not draw a two-dimensional histogram; what does is A` — even though the spelling was accepted a moment earlier.

```text
plot/options.py   SPELLINGS["TRI"] = "TRI"        a spelling ROOT accepts
                  _HIST2 |= {"TRI"}               what a 2-D histogram may be drawn as
plot/grid.py      ORDER += ("TRI", _triangles)    the builder that makes the layer
                  _triangles() -> [Triangles(...)]
plot/model.py     class Triangles(NamedTuple)     x, y, z, palette, scale, triangles
plot/backends/    one entry per module, keyed by the layer class
```

## One entry per backend, or a KeyError

Every backend dispatches through a dict keyed by the layer class (`DRAWN[type(layer)](...)` in matplotlib and bokeh, `WRITTEN` in the text backend, a table in `withplotly`). A new class with no entry is a `KeyError` at draw time, not a refusal. The cheap shape is to reuse what a backend already does with its 3-D layers: `matplotlib`, `bokeh` and the text backend all route `Surface`/`Cloud` to a handler that raises a sentence naming `backend='plotly'`, so a `Triangles` layer maps straight onto it.

## Delaunay already knows the triangles

`xrdroot.maths.Delaunay(x, y, z)` carries `.triangles` as an `(n, 3)` array of vertex indices, plus `.interpolate(x, y)`. For a histogram the centres are a regular grid (`np.meshgrid` over `_centres(edges)`), so the triangulation is the regular one, and plotly wants exactly `go.Mesh3d(x, y, z, i=..., j=..., k=..., intensity=z)`.

## How to check it

```bash
PYTHONPATH=src python -c "
from xrdroot import Histogram, TRandom3
h = Histogram.book('h2', (9, -3, 3), (9, -3, 3)); r = TRandom3(3)
h.fill(r.gaus(0,1,n=800), r.gaus(0,1.2,n=800))
print(sorted({t.type for t in h.plot(backend='plotly', option='TRI').data}))"   # ['mesh3d']
PYTHONPATH=src python -m pytest -q tests/test_plot_options.py tests/test_plot_matplotlib.py
```
