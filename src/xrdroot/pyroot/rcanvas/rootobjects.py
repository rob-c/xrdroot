"""ROOT 6 objects on a ROOT 7 canvas: what its ``TObjectDrawable``s hold, as ROOT 6 paints it.

ROOT 7 hands a histogram or a function on an ``RPad`` to ROOT 6's painters, in a pad with the
margins of the ``RFrame`` beside it. So does this: every pad that holds such objects is a
``TPad`` at the same place of one canvas, see-through, drawn by :mod:`xrdroot.canvas` onto the
figure the rest of the ROOT 7 canvas is drawn on.

A drawable's own attributes, where one was set, are drawn in place of the object's, which
keeps its: ROOT changes the copy it sends to the page.
"""

from __future__ import annotations

import math
from typing import Any, NamedTuple

from ..graphics.colors import TColor, rgb_of
from ..graphics.frames import frame_histogram
from ..graphics.pads import TPad
from .attrs import Attrs, RColor
from .drawables import TObjectDrawable
from .kinds import RAttrFill, RAttrLine, RAttrMarker

__all__ = ["Formula", "Held", "holds", "is_formula", "paint_formulas", "paint_objects",
           "sample_of"]  # fmt: skip

#: The groups a drawable and a ROOT 6 object share: the group, the object's name for it, and
#: the members both have.
SHARED = (("line", "Line", ("color", "width", "style")), ("fill", "Fill", ("color", "style")),
          ("marker", "Marker", ("color", "size", "style")))  # fmt: skip
#: ROOT 6's fonts of each family: upright, slanted, bold, and both.
FACES = {
    "Times": (13, 1, 2, 3),
    "Arial": (4, 5, 6, 7),
    "Courier": (8, 9, 10, 11),
}
#: The precision of a ``TAttText`` font whose size is in pixels.
PIXELS = 3
#: How much smaller than asked ROOT 6 draws a text in a picture - FreeType's scale, and
#: ``TASImage``'s - which the page ROOT 7 draws in does not: its letters are the size asked.
SHRUNK = 0.93376068 * 0.985
#: How many pixels a marker of size 1 is across.
MARK = 8.0
#: A fill style that lets what is under the pad show.
CLEAR = 4000


class Held(NamedTuple):
    """A pad's ROOT 6 objects: where the pad is on the canvas, in fractions of it from its
    bottom left, its frame and that's margins if it has one, and the drawables."""

    place: tuple[float, float, float, float]
    margins: tuple[float, float, float, float] | None
    frame: Any
    items: list[TObjectDrawable]


class Formula(NamedTuple):
    """A text with markup: where on the canvas and how tall, in pixels, and its attributes."""

    content: str
    at: tuple[float, float]
    size: float
    text: Any


class _Sheet(TPad):
    """The canvas the pads are on, which no list of canvases has and no window shows."""

    def __init__(self, size: tuple[float, float]) -> None:
        super().__init__("rcanvas", "")
        self.members.update(fCw=int(size[0]), fCh=int(size[1]))

    def GetWw(self) -> int:
        return int(self.members["fCw"])

    def GetWh(self) -> int:
        return int(self.members["fCh"])


def holds(item: Any) -> bool:
    """Whether ``item`` is a ROOT 6 object to draw."""
    return isinstance(item, TObjectDrawable) and item.object is not None


def _changed(item: TObjectDrawable) -> list[tuple[str, Any]]:
    """The object's setters for the attributes given to the drawable, and what each is given."""
    made: list[tuple[str, Any]] = []
    for group, named, members in SHARED:
        mine: Attrs = getattr(item, group)
        default = type(mine)()
        for member in members:
            value = getattr(mine, member)
            if value != getattr(default, member):
                made.append((f"Set{named}{member.capitalize()}", _plain(value)))
    return made


def _plain(value: Any) -> Any:
    """An attribute as ROOT 6 has it: a colour by its number."""
    return TColor.GetColor(*value.rgba[:3]) if isinstance(value, RColor) else value


def _restyled(item: TObjectDrawable) -> Any:
    """The object to draw: itself, or a copy in the attributes its drawable was given."""
    given = [(name, value) for name, value in _changed(item) if hasattr(item.object, name)]
    if not given:
        return item.object
    made = item.object.Clone()
    for name, value in given:
        getattr(made, name)(value)
    return made


def _enlarged(axis: Any) -> None:
    """An axis's letters as big as the page has them, and its title where it was: the distance
    to it is so many of its sizes."""
    for size, setter in ((axis.GetLabelSize(), axis.SetLabelSize),
                         (axis.GetTitleSize(), axis.SetTitleSize)):  # fmt: skip
        if size < 1.0:  # of the pad, and not in pixels
            setter(size / SHRUNK)
    axis.SetTitleOffset(axis.GetTitleOffset() * SHRUNK)


def _paged(item: TObjectDrawable) -> Any:
    """The object as ROOT 7's page draws it: its axes' letters not shrunk, and its markers a
    whole number of pixels from the middle to the edge, which is then gone round with a pen."""
    made = _restyled(item)
    if not made.InheritsFrom("TH1"):
        return made
    made = made.Clone() if made is item.object else made
    for axis in (made.GetXaxis(), made.GetYaxis()):
        _enlarged(axis)
    across = MARK * made.GetMarkerSize()
    made.SetMarkerSize((2 * round(across / 2) + 1) / MARK)
    return made


def _ranged(frame: Any) -> bool:
    """Whether a frame's axes were given ranges; else they are the first object's."""
    return bool(frame.x.min < frame.x.max and frame.y.min < frame.y.max)


def _axes(pad: TPad, frame: Any) -> None:
    """The axes an ``RFrame`` was told to draw, as the histogram a ``TPad`` is framed by: their
    ranges, which scale is logarithmic, and their titles and labels where a size was given."""
    x, y = frame.x, frame.y
    made = frame_histogram(x.min, y.min, x.max, y.max, f";{x.title.value};{y.title.value}")
    for axis, given in ((made.GetXaxis(), x), (made.GetYaxis(), y)):
        for part, size in (("Title", given.title.size), ("Label", given.labels.size)):
            if size < 1.0:  # of the pad, as ROOT 6 has it, and not the attributes' own pixels
                getattr(axis, f"Set{part}Size")(size)
        _enlarged(axis)
    pad.members.update(fLogx=int(bool(x.log)), fLogy=int(bool(y.log)),
                       fGridx=int(frame.gridX), fGridy=int(frame.gridY))  # fmt: skip
    pad.add(made, "")


def _whole(value: float) -> int:
    """JavaScript's ``Math.round``, which takes a half up."""
    return math.floor(value + 0.5)


def _framed(held: Held, size: tuple[float, float]) -> tuple[float, float, float, float]:
    """The margins of a pad's frame with its edge and its size whole pixels, as a page has it."""
    assert held.margins is not None
    left, right, bottom, top = held.margins
    across, up = held.place[2] * size[0], held.place[3] * size[1]
    first, last = _whole(across * left), _whole(across * (1 - left - right))
    high, tall = _whole(up * top), _whole(up * (1 - bottom - top))
    return first / across, 1 - (first + last) / across, 1 - (high + tall) / up, high / up


def _pad(sheet: _Sheet, number: int, held: Held) -> None:
    """One pad of the sheet, and the objects in it."""
    x, y, width, height = held.place
    pad = TPad(f"rpad_{number}", "", x, y, x + width, y + height)
    pad.members.update(fFillStyle=CLEAR, fFrameFillStyle=CLEAR, fBorderMode=0, paged=True)
    if held.margins is not None:
        pad.SetMargin(*_framed(held, (sheet.GetWw(), sheet.GetWh())))
    sheet._adopt(pad, number)
    if held.frame is not None and held.frame.drawAxes and _ranged(held.frame):
        _axes(pad, held.frame)
    for item in held.items:
        pad.add(_paged(item), item.option)


def paint_objects(figure: Any, size: tuple[float, float], pads: list[Held]) -> None:
    """Every pad's ROOT 6 objects drawn on ``figure``, which is ``size`` pixels."""
    from ..graphics.snapshot import model

    sheet = _Sheet(size)
    for number, held in enumerate(pads, 1):
        _pad(sheet, number, held)
    model(sheet).plot(figure)
    for axes in figure.axes:
        _clipped(axes, {f"rpad_{n}": held.place for n, held in enumerate(pads, 1)}, size)


def _clipped(axes: Any, places: dict[str, tuple[float, float, float, float]],
             size: tuple[float, float]) -> None:  # fmt: skip
    """What a pad draws past its own edge cut off there, as ROOT's page cuts it: a label under
    a frame that reaches the pad's bottom is not drawn over the pad below."""
    from matplotlib.transforms import Bbox

    if axes.get_label() not in places:
        return
    (x, y, width, height), (across, up) = places[axes.get_label()], size
    edge = Bbox.from_bounds(x * across, y * up, width * across, height * up)
    for artist in axes.get_children():
        if not (artist.get_clip_on() and artist.get_clip_box() is not None):
            artist.set_clip_box(edge)
            artist.set_clip_on(True)


def is_formula(content: str) -> bool:
    """Whether a text has ``TLatex``'s markup in it, which every text of ROOT 7's is read for."""
    return "#" in content or "^{" in content or "_{" in content


def paint_formulas(figure: Any, size: tuple[float, float], written: list[Formula]) -> None:
    """Every formula drawn as ROOT 6 lays one out, over all the figure will have."""
    from ..graphics.snapshot import model
    from ..graphics.text import TLatex

    sheet = _Sheet(size)
    sheet.members.update(fFillStyle=CLEAR, fBorderMode=0)
    for one in written:
        made = TLatex(one.at[0] / size[0], one.at[1] / size[1], one.content)
        made.SetNDC()
        made.SetTextFont(10 * _face(one.text.font) + PIXELS)
        made.SetTextSize(one.size)
        made.SetTextAlign(int(one.text.align))
        made.SetTextAngle(float(one.text.angle))
        made.SetTextColor(_plain(_made(one.text.color)))
        sheet.add(made, "")
    before = len(figure.axes)
    model(sheet).plot(figure)
    for axes in figure.axes[before:]:
        axes.set_zorder(2)


def _made(colour: Any) -> RColor:
    return colour if isinstance(colour, RColor) else RColor(str(colour))


def _face(font: Any) -> int:
    """ROOT 6's number for a font: Helvetica unless it is Times or Courier, then its style."""
    faces = FACES.get(str(font.family).partition(" ")[0], FACES["Arial"])
    return faces[int(font.style not in ("", "normal")) + 2 * int(font.weight == "bold")]


def sample_of(item: TObjectDrawable) -> tuple[RAttrLine, RAttrFill, RAttrMarker]:
    """The attributes a legend's sample of ``item`` is drawn with: the object's own, as ROOT 7
    has them, beneath any the drawable was given."""
    shown = _restyled(item)
    made = (RAttrLine(), RAttrFill(), RAttrMarker())
    for attributes, (_, named, members) in zip(made, SHARED, strict=True):
        for member in members:
            getter = getattr(shown, f"Get{named}{member.capitalize()}", None)
            if getter is not None:
                setattr(attributes, member, _modern(member, getter()))
    return made


def _modern(member: str, value: Any) -> Any:
    """An object's attribute as ROOT 7 has it: a colour by what it is made of, a marker's
    size in the pixels ROOT 6's is eight of."""
    if member != "color":
        return 8.0 * value if member == "size" else value
    return RColor(*(round(255 * part) for part in rgb_of(int(value))))
