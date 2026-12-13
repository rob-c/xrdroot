"""A widget tree, read off the recorded objects, and independent of any toolkit.

A macro builds a ``TGMainFrame`` of frames and buttons; what it built is a tree of nodes with a
kind, a text and a size. Keeping that tree neutral is what lets one recorded layout be drawn by
Qt, by plotly or by matplotlib without the recorded classes knowing which.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = ["Node", "node_of"]


@dataclass
class Node:
    """One widget of a layout: what it is, what it says, how big it is, what is inside it."""

    #: The ROOT class name, which is what tells a button from a frame.
    kind: str
    #: The text a widget was given, empty for a frame.
    text: str = ""
    #: The size the macro asked for, zero when it asked for none.
    width: int = 0
    height: int = 0
    #: The children, in the order they were added.
    children: list[Node] = field(default_factory=list)
    #: The pad or canvas embedded in this widget, which a backend draws if it can.
    canvas: Any = None


def node_of(widget: Any) -> Node:
    """The tree of a recorded widget: its own kind and text, and its children's.

    Its size is the one the macro meant for it, where it knows: batch mode's own layout is for
    letters five pixels wide, and what is drawn here has real ones.
    """
    held = (getattr(widget, "_width", 0), getattr(widget, "_height", 0))
    width, height = getattr(widget, "_meant", held)
    return Node(
        kind=str(getattr(widget, "ClassName", "")),
        text=str(getattr(widget, "_text", "")),
        width=int(width),
        height=int(height),
        children=[node_of(child) for child in getattr(widget, "_children", ())],
        canvas=getattr(widget, "_canvas", None),
    )
