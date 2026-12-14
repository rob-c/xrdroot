"""A canvas out of a file: ``(TCanvas *)f.Get("c1")``, the reverse of :mod:`.padfile`.

:mod:`xrdroot.canvas` reads a canvas as what it was, to be drawn. A macro wants the
``TCanvas``: to ``cd`` into it, find the histogram it drew, draw something more and save it
again. So its members become those of a canvas here and everything its pads draw becomes the
object of its class, a pad in a pad likewise, with the option each was drawn with.

As ROOT has it, a canvas read is the current pad at once and is listed among the canvases only
when it is drawn. The colours saved beside it become the session's.
"""

from __future__ import annotations

from typing import Any

from ...canvas import Canvas, Pad
from ..core.wrapping import flat_members, from_members, register, register_members, wrap
from .canvas import TCanvas
from .colors import TColor
from .pads import TPad, set_current

__all__ = ["canvas_from"]

#: The sizes a canvas adds to its pad, which its record keeps.
SIZES = ("fCw", "fCh", "fWindowTopX", "fWindowTopY", "fWindowWidth", "fWindowHeight")


def canvas_from(read: Canvas) -> TCanvas:
    """The ``TCanvas`` a canvas read from a file was."""
    _coloured(read)
    made = TCanvas.__new__(TCanvas)  # one made by its constructor would be listed and sized
    _filled(made, read)
    made.members.update({name: int(read.canvas.get(name, 0)) for name in SIZES})
    made.members.update(fCw=read.width, fCh=read.height)
    set_current(made)
    return made


def _from_members(members: Any) -> TCanvas:
    """The canvas of a file still open for writing, which is read back as its members."""
    return canvas_from(Canvas("TCanvas", members))


def _filled(made: TPad, read: Pad) -> None:
    """Make ``made`` the pad ``read`` was: its members, then what it draws, in order."""
    TPad.__init__(made)
    flat = flat_members(read.members)
    made.members.update({name: flat[name] for name in made.members if name in flat})
    made.number = int(flat.get("fNumber", 0))
    for obj, option in read.primitives:
        made.primitives.append((_drawn_in(made, obj), option))


def _drawn_in(mother: TPad, obj: Any) -> Any:
    """One thing a pad draws, as the namespace has it - as it was read, for what it has not."""
    if isinstance(obj, Pad):
        pad = TPad.__new__(TPad)
        _filled(pad, obj)
        pad.mother = mother
        return pad
    made = from_members(str(getattr(obj, "classname", "")), obj)
    return wrap(obj) if made is None else made


def _coloured(read: Canvas) -> None:
    """Give the session the colours the canvas was saved with: a session that had made some of
    its own saves every one, and the numbers its objects keep mean those."""
    for table in read.colors[:1]:
        for colour in table:
            row = flat_members(colour.members)
            red, green, blue = (float(row[name]) for name in ("fRed", "fGreen", "fBlue"))
            TColor(int(row["fNumber"]), red, green, blue, str(row["fName"]), float(row["fAlpha"]))


register(kind=Canvas, factory=canvas_from)
register_members("TCanvas", _from_members)
