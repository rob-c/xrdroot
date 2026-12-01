"""``xrdroot.gui``: one Qt window per canvas, over the pictures this project already draws.

ROOT's GUI is 213 classes of ``TG*`` widget code - a tree view, a browser, a text
editor, colour pickers - and reimplementing it verbatim would be a second project.
What a tutorial actually does interactively is smaller than that: open a canvas,
switch an axis to log, change a range, save the picture, and open the fit panel.
This package is that window and nothing else, and it owns no drawing code: the
picture comes from :mod:`xrdroot.plot` (or :mod:`xrdroot.canvas` for ROOT's exact
pixels), the window only shows it and writes the changes back.

Qt is optional and imported lazily. Without PySide6 the package still imports and
:func:`show` refuses in a full sentence naming the extra to install, so a headless
run never trips over a missing GUI.
"""

from __future__ import annotations

from typing import Any

__all__ = ["CanvasWindow", "Node", "backends", "figure_json", "node_of", "render",
           "render_3d", "serve", "show"]  # fmt: skip


def __getattr__(name: str) -> Any:
    """The parts that need Qt, imported when they are asked for."""
    if name == "CanvasWindow":
        from .window import CanvasWindow

        return CanvasWindow
    if name in ("Node", "node_of"):
        from . import tree

        return getattr(tree, name)
    if name in ("backends", "render", "render_3d"):
        from . import layout

        return getattr(layout, name)
    if name in ("figure_json", "serve"):
        from . import dash

        return getattr(dash, name)
    raise AttributeError(name)


def show(obj: Any, **options: Any) -> Any:
    """Open ``obj`` in a window and return it; the window keeps the app alive."""
    from .window import CanvasWindow

    window = CanvasWindow(obj, **options)
    window.show()
    return window
