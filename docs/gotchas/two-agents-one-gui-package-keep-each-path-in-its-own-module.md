---
title: "Two agents, one gui package: keep each path in its own module"
kind: "gotcha"
summary: "A second agent's gui/__init__.py overwrote the layout API and broke ten tests; put each path in its own module and serve both lazily, then aim --cov at the modules under test."
tags: [gui, concurrency, coverage, package, api]
created: "2026-11-30T16:52:05.987Z"
updated: "2026-11-30T16:52:05.987Z"
---
Two agents built different things in `src/xrdroot/gui/` on the same night: a **canvas window** (`show`, `CanvasWindow`, `dash.serve`) that shows a live picture and writes edits back, and a **recorded-layout engine** (`render`, `render_3d`, `backends`) that draws what a macro built. The second was overwritten by the first's `__init__.py`, and ten tests failed with `AttributeError: render_3d`.

```bash
ls src/xrdroot/gui/            # __init__.py dash.py html.py layout.py qt.py three_d.py tree.py window.py
PYTHONPATH=$PWD/src python -c "import xrdroot.gui as G; print(G.show, G.render, G.render_3d, G.Node)"
git log --oneline -2 -- src/xrdroot/gui/__init__.py   # 56c6d3ec replaced b4783370's API
```

```mermaid
flowchart LR
    A["gui/__init__.py"] --> B["window path: show, CanvasWindow, serve, figure_json"]
    A --> C["layout path: backends, render, render_3d, Node, node_of"]
    C --> D["gui/layout.py — the functions, in their own module"]
    C --> E["gui/tree.py — Node"]
    D --> F["qt.py: QLabel pixmap · html.py: data: URL"]
```

## The reconciliation that holds

Keep both, and put the layout functions in **`gui/layout.py`** rather than in `__init__.py`, with `__init__` serving all names lazily through `__getattr__`:

```python
if name in ("Node", "node_of"):        from . import tree;   return getattr(tree, name)
if name in ("backends", "render", "render_3d"):
                                       from . import layout; return getattr(layout, name)
```

A module each keeps either side from silently deleting the other's names, and the lazy `__getattr__` means neither imports Qt or plotly at package import.

## The coverage trap that follows

`pytest --cov=xrdroot.gui` then measures **the other agent's `window.py` and `dash.py`** as well, and reports 75.77 % with every one of the tests passing. Aim the flag at the modules under test:

```bash
pytest -q --cov=xrdroot.gui.layout --cov=xrdroot.gui.tree --cov=xrdroot.gui.qt \
          --cov=xrdroot.gui.html --cov=xrdroot.gui.three_d --cov=xrdroot.pyroot.core.guirecords
# Required test coverage of 100.0% reached. 31 passed
```

## What the digit set adds

`TEvePointSet` and `TEveDigitSet` keep every `AddDigit(x, y, z, value)` — returning its index as ROOT does — with `GetDigit`, `GetNdigits` and `Reset`, and the 3-D backend draws one marker per point instead of a single marker at `SetV`.
