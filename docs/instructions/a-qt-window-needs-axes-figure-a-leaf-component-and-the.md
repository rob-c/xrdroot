---
title: "A Qt window needs axes.figure, a leaf component and the offscreen platform"
kind: "instruction"
summary: "plot() returns the Axes not the Figure, the gui component may not import pyroot so the gVirtualX seam belongs in canvas, and Qt tests need QT_QPA_PLATFORM=offscreen with importorskip."
tags: [plot, matplotlib, qt, pyside6, components, headless, gui]
created: "2026-11-30T16:26:23.333Z"
updated: "2026-11-30T16:26:23.333Z"
---
Adding a window or an HTML export touches three rules at once, and each one fails loudly if broken: what `plot()` hands back, which component may import which, and how a Qt test runs without a display. All three bit this session.

```mermaid
flowchart LR
  A["xrdroot.plot.plot(obj, backend='matplotlib')"] -->|"returns the Axes,<br/>not the Figure"| B["axes.figure (or get_figure())"]
  B --> C["figure.savefig(bytes)"]
  C --> D["QImage.fromData -> QPixmap"]
  E["xrdroot.gui<br/>(owned by graphics)"] -.->|"forbidden"| F["xrdroot.pyroot.graphics.virtualx"]
  E -->|"legal"| G["xrdroot.canvas.virtualx<br/>re-exported by pyroot"]
```

## `plot()` gives you the backend's own object

`plot(obj, backend="matplotlib")` returns the **Axes**; `Axes.savefig` does not exist. Use `axes.figure` (or `axes.get_figure()`) before saving:

```python
axes = plot(obj, backend="matplotlib", **style)
figure = getattr(axes, "figure", axes)
figure.savefig(target, format="png", dpi=110)
```

Plotly returns a `Figure`, bokeh a `Figure`, text a `str` — which is why `plot/html.py` asks the *backend module* for HTML (`withplotly.html`) instead of duck-typing the returned object.

## The GUI is a leaf, so it cannot reach `pyroot`

`xrdroot.gui` is owned by the `graphics` component, and `pyroot` imports graphics. A top-level `from ..pyroot.graphics.virtualx import ...` in the window therefore fails `tools/components.py check` with `graphics -> xrdroot.pyroot.graphics.virtualx [edge]`, because `graphics` must not depend on `pyroot`. Two legal shapes: put the seam in `xrdroot.canvas.virtualx` (inside graphics) and let `pyroot/graphics/virtualx.py` re-export it, or inject a callable through `xrdroot.plugins`.

## Qt tests run headless

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python -m pytest -q tests/test_gui_and_html.py
```

Guard with `pytest.importorskip("PySide6")` so a machine without Qt skips instead of failing, and keep `gVirtualX` at `batch` in the fixture — a window that leaves the Qt system installed makes later canvas tests compare against nothing.

## A gate piped through `tail` still exits 0

`mypy src/xrdroot/gui | tail -3 && git commit ...` committed a tree with two mypy errors. Capture the status instead:

```bash
mypy src/xrdroot/gui > /tmp/mypy.txt 2>&1; status=$?; tail -3 /tmp/mypy.txt
[ $status -eq 0 ] || exit $status
```
