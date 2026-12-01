"""Painting through a painter, the way ROOT asks ``THistPainter`` for a histogram's pixels.

ROOT's pad does not know how a histogram is drawn: it looks the primitive's class up, finds
the painter registered for it, and asks that. The registry here is the same seam - a painter
answers ``paint(pad, primitive, option)`` - so a drawing path can be moved onto it without the
canvas learning which class it is drawing.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

__all__ = ["Painter", "painter_for", "register"]


@runtime_checkable
class Painter(Protocol):
    """What a painter answers: the primitive's pixels, for one option string."""

    def paint(self, pad: Any, primitive: Any, option: str = "") -> Any:
        """Draw ``primitive`` on ``pad`` as ``option`` asks, and answer what was drawn."""


#: The painter each class name is drawn by, in the order they were registered.
_PAINTERS: dict[str, Any] = {}


def register(classname: str, painter: Any) -> None:
    """Give a class its painter; the name ROOT would look up, and the painter itself."""
    _PAINTERS[str(classname)] = painter


def painter_for(primitive: Any) -> Any:
    """The painter registered for a primitive, or ``None`` where the class has none yet."""
    name = primitive if isinstance(primitive, str) else type(primitive).__name__
    found = _PAINTERS.get(str(name))
    if found is None and not isinstance(primitive, str):
        found = _PAINTERS.get(str(getattr(primitive, "classname", name)))
    return found
