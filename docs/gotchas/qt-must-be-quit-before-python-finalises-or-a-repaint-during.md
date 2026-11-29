---
title: "Qt must be quit before Python finalises, or a repaint during shutdown raises"
kind: "gotcha"
summary: "A window left mapped at the end of a batch run is repainted while Python finalises, and that paint's lazy matplotlib import fails with `sys.meta_path is None` — quit Qt from an atexit hook that unmaps the tree first."
tags: [qt, gui, shutdown, atexit, matplotlib, offscreen]
created: "2026-11-29T13:25:54.296Z"
updated: "2026-11-29T13:25:54.296Z"
---
A GUI macro run to completion under `python -m xrdroot run gui_macro.C` with a window still mapped ends with `ImportError: sys.meta_path is None, Python is likely shutting down`, and the traceback is inside your own paint code, not Qt. What happens: the interpreter finalises, Qt repaints a widget it still owns, the paint path imports matplotlib (for `TRootEmbeddedCanvas` it re-draws the pad's figure), and imports are impossible by then. The same shape bites any lazy import reached from a `paintEvent`, a `__del__` or a `closeEvent`.

## The fix

Quit Qt from an `atexit` hook registered when the `QApplication` is made, and unmap the window tree first so nothing is left to repaint:

```python
atexit.register(shutdown_qt)      # in backend.application(), once

def shutdown_qt() -> None:
    from .client import gClient
    _close_all(gClient.GetRoot())  # deepest first: UnmapWindow()
    _loaded["app"].quit()
```

A paint that still runs during shutdown must also answer nothing instead of raising: wrap the lazy import and return `None` on `ImportError`.

```mermaid
flowchart LR
    A["batch macro ends"] --> B{"window still mapped?"}
    B -->|yes, no hook| C["Python finalises<br/>Qt repaints<br/>paint imports matplotlib<br/>ImportError: sys.meta_path is None"]
    B -->|"yes, atexit hook"| D["unmap the tree, quit Qt<br/>then finalise"]
```

## How to tell it worked

`QT_QPA_PLATFORM=offscreen python -m xrdroot run <file>` exits 0 with no `sys.meta_path` line on stderr; before the hook the same command printed it after the macro's own output, which is why it looks like a crash in the tutorial rather than in the teardown.
