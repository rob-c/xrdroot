"""Drawing a recorded widget tree: Qt for real widgets, HTML where there is no toolkit.

Separate from :mod:`.window`, which shows a live canvas and writes the edits back: this path
takes what a macro *built* - a ``TGMainFrame`` of frames and buttons - and draws it, because a
recorded layout has no canvas to edit.
"""

from __future__ import annotations

from typing import Any

from ..errors import UnsupportedFeatureError
from .tree import Node, node_of

__all__ = ["backends", "render", "render_3d"]


def backends() -> list[str]:
    """Which backends can draw here, the preferred one first."""
    from . import html, qt

    return [name for name, module in (("qt", qt), ("html", html)) if module.available()]


def render_3d(elements: Any, path: str) -> str:
    """Draw Eve elements as a rotating 3D figure, returning the path written."""
    from . import three_d

    return three_d.render(elements, path)


def render(widget: Any, path: str, backend: str | None = None) -> str:
    """Draw a recorded widget or a :class:`Node` into ``path`` and return the path written."""
    from . import html, qt

    modules = {"qt": qt, "html": html}
    chosen = backend or (backends() or [""])[0]
    if chosen not in modules:
        raise UnsupportedFeatureError(
            "no GUI backend can draw here: PySide6 and plotly are dependencies of xrdroot, so "
            "this install is incomplete - reinstall with `pip install --force-reinstall xrdroot`."
        )
    node = widget if isinstance(widget, Node) else node_of(widget)
    return str(modules[chosen].render(node, path))
