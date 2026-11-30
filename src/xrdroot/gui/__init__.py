"""Drawing what a macro built: Qt when it is there, HTML when it is not.

The recorded GUI and Eve classes keep what a macro asked of them; this turns that record into
something a person can look at. Qt first, because it gives real widgets; the HTML backend second,
because it needs no display at all. Neither is imported until it is used, so a kit without a GUI
extra pays nothing for this package existing.
"""

from __future__ import annotations

from typing import Any

from ..errors import UnsupportedFeatureError
from .tree import Node, node_of

__all__ = ["Node", "backends", "node_of", "render", "render_3d"]


def backends() -> list[str]:
    """Which backends can draw here, the preferred one first."""
    from . import html, qt

    found = [name for name, module in (("qt", qt), ("html", html)) if module.available()]
    return found


def render_3d(elements: Any, path: str) -> str:
    """Draw Eve elements as a rotating 3D figure, returning the path written."""
    from . import three_d

    return three_d.render(elements, path)


def render(widget: Any, path: str, backend: str | None = None) -> str:
    """Draw a recorded widget or a :class:`Node` into ``path`` and return the path written.

    ``backend`` names one of :func:`backends`; left out, the first available one is used.
    """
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
