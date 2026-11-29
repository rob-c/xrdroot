---
title: "ROOT's GUI classes: a Qt-free window tree, painted by Qt when a window opens"
kind: "architecture"
summary: "ROOT's TG widgets live in xrdroot.pyroot.gui as a Qt-free window tree that Qt paints when a window is mapped; 10 of ROOT's 34 GUI tutorials now run end-to-end under QT_QPA_PLATFORM=offscreen."
tags: [gui, qt, tgmainframe, trootembeddedcanvas, pyside6, tutorials]
created: "2026-11-29T12:30:14.397Z"
updated: "2026-11-29T12:30:14.397Z"
---
ROOT's GUI classes now exist in `xrdroot.pyroot.gui` and are drawn by Qt, which is an optional extra. The split that makes it work is: the window tree, the layout arithmetic and the signal routing are **plain Python** (`layout.py`, `widgets.py`), so a macro builds and measures its windows with no Qt installed — that is why a GUI macro can run under `xrdroot run` in batch, as `root -b -q` runs one — and Qt is imported only when a window is actually mapped, by `backend.py`, which tries PySide6 and then PyQt6.

Measured on 2026-11-29 with ROOT 6.40.04's own `tutorials/visualisation/gui`: **10 of the 34 files run to completion** under `QT_QPA_PLATFORM=offscreen`, where before this none did (every one refused at `TControlBar` or `TGMainFrame`). The 24 that stop are each one missing name; the list is one `xrdroot run <file>` away.

## The rule that keeps it honest

`backend.available()` decides everything: with no binding, `MapWindow` records that the tree is mapped and returns, `GetWidget()` answers `None`, and every accessor still works. With a binding, each node builds its Qt widget on demand (`_build`), inside its parent's (`_qt_parent`), and `backend.application()` sets `QT_QPA_PLATFORM=offscreen` when there is no display — so CI drives real widgets.

A class whose whole point is machinery that is not here refuses in a sentence (a missing name already answers `ROOT has TGHtml; xrdroot.pyroot does not yet`). The engine is never asked to know about Qt: `pyroot/gui/` is the adapter, and `TGFont`, `TGC`-style GC bits and X11 handles answer `None` rather than pretending.

## How to tell it worked

```bash
PYTHONPATH=$PWD/src QT_QPA_PLATFORM=offscreen \
  .venv/bin/python -m pytest -q tests/test_pyroot_gui_widgets.py tests/test_pyroot_gui_qt.py
# 36 passed - the first file needs no Qt, the second skips cleanly without one
```

```mermaid
flowchart LR
    A["macro: TGMainFrame / AddFrame / MapWindow"] --> B["window tree, TGLayoutHints"]
    B --> C{"Qt installed?"}
    C -->|no| D["tree measured, nothing shown<br/>(ROOT's batch mode)"]
    C -->|yes| E["QWidget per node, built inside its parent"]
    E --> F["TRootEmbeddedCanvas paints the pad's<br/>matplotlib figure as a QImage"]
```
