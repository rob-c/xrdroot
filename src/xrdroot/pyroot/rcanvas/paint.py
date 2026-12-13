"""The image of a ROOT 7 canvas: its pads and what they hold, drawn into a picture file.

ROOT shows a canvas in a web browser and makes its PNG, JPEG or SVG there, the
page's own drawing code placing every primitive. Run in batch, as xrdroot runs,
there is no browser, so this draws the same scene with matplotlib: a pad is a
rectangle of the image, its frame the rectangle the pad's margins leave, and a
primitive's lengths are that fraction of them - ``0.1_normal`` a tenth of the
pad, ``20_px`` twenty pixels - with ``0`` at the pad's bottom left, as ROOT 7
measures a canvas.

A pave is placed as ROOT's own image places one: bound to a corner of the frame
when ``onFrame`` (else of the pad), its width, height and offsets fractions of
the pad, whichever it is bound to, and the text inside it sized the same way.
``RLegend(RPadPos(0.4, 0.2), RPadExtent(0.4, 0.3))`` on a 500 by 400 pad with a
frame from 50 pixels in is a box 200 by 132 pixels at (175, 99), which is what
ROOT writes for it.

Two of ROOT's own conventions are read as ROOT's image has them. A text size
below one is that fraction of the height of the pad, and one at or above it is
pixels: ``text.size = 0.05`` on a pad 400 pixels tall is a font 20 pixels tall,
while the attributes' default of 12 is twelve pixels. And a length in ``user``
units is drawn as the same fraction of the pad, those being the frame's axes
and this picture having no axis to map them onto.

A sub-pad's place is the one height counted from the top: ``RPadPos(0, 0)`` is the pad's top
left corner, as ROOT's page puts it. A ROOT 6 object is drawn by ROOT 6's painters
(:mod:`.rootobjects`), over what its pad drew before the first of them and under what it drew
after. What the picture cannot hold is named once, in a warning: a frame's axes, and a font to
be fetched.
"""

from __future__ import annotations

import copy
import math
import os
from collections.abc import Callable, Iterator
from typing import Any, NamedTuple

from ...canvas import styles
from ...errors import UnsupportedFeatureError
from ..core.messages import message
from .attrs import RColor
from .drawables import (
    Primitive,
    RAxisDrawable,
    RBox,
    RFrameTitle,
    RLegend,
    RLegendEntry,
    RLine,
    RMarker,
    RPave,
    RPaveText,
    RText,
    TObjectDrawable,
)
from .kinds import RAttrBorder, RAttrFill, RAttrLine, RAttrMarker, RAttrText, Unset
from .lengths import length, position
from .pads import RFrame, RPad
from .rootobjects import (
    Formula,
    Held,
    holds,
    is_formula,
    paint_formulas,
    paint_objects,
    sample_of,
)

__all__ = ["FORMATS", "Rect", "Site", "paint", "save"]

#: matplotlib's points to the inch. A figure of this resolution has a point to the pixel, and
#: is what a canvas is drawn on unless it holds a ROOT 6 object: ROOT 6's painters have a
#: resolution of their own, at which a pixel is :func:`_points` long.
DPI = 72.0

#: The suffixes a canvas is written with.
FORMATS = frozenset({".png", ".jpg", ".jpeg", ".svg", ".pdf", ".eps", ".ps"})

#: The line styles of ROOT's page that are not solid, each the pixels it draws and leaves by
#: turns, whatever the line's width: ``root_line_styles`` in ``TAttLineHandler.mjs``.
DASHES = {
    2: (3, 3), 3: (1, 2), 4: (3, 4, 1, 4), 5: (5, 3, 1, 3), 6: (5, 3, 1, 3, 1, 3, 1, 3),
    7: (5, 5), 8: (5, 3, 1, 3, 1, 3), 9: (20, 5), 10: (20, 10, 1, 10), 11: (1, 3),
}  # fmt: skip

#: ROOT's hatches, for the fill styles 3001 to 3025.
HATCHES = ("/", "\\", "|", "-", "+", "x", "//", "\\\\", "||", "--", "++", "xx")

#: ROOT 7's marker styles, as matplotlib's.
MARKERS = {1: ".", 2: "+", 3: "*", 4: "o", 5: "x", 6: "s", 7: "o", 8: "*"}

#: ``RAttrText``'s alignments, as matplotlib places a text.
ALIGNS = {11: ("left", "bottom"), 12: ("left", "center"), 13: ("left", "top"),
          21: ("center", "bottom"), 22: ("center", "center"), 23: ("center", "top"),
          31: ("right", "bottom"), 32: ("right", "center"), 33: ("right", "top")}  # fmt: skip


#: How far under a text's position its baseline is drawn, as a fraction of its size: on it for
#: a text standing on the position, half the height of an ``x`` for one centred on it, and what
#: ROOT's page moves one hanging from it by.
BASELINES = {"bottom": 0.0, "center": 0.26, "top": 0.8}

#: Arial, and the faces that are drawn in its place, by the names they are installed under.
SANS = ("Arial", "Helvetica", "Liberation Sans")

#: How much wider than it is a label is taken to be when it is fitted to its room.
SPARE = 1.05

#: How tall a line of Arial is for its size: its ascent and its descent.
LINE = 1.117

#: The space a legend leaves at each side of a sample or a label, as a fraction of its width.
MARGIN = 0.02


class Rect(NamedTuple):
    """A rectangle of the image, in pixels, from its bottom-left corner."""

    x: float
    y: float
    width: float
    height: float

    @property
    def top(self) -> float:
        return self.y + self.height

    @property
    def middle(self) -> float:
        return self.y + self.height / 2.0


class Site(NamedTuple):
    """What a primitive is drawn on: the pad it is on, and the frame its ``onFrame`` binds it to."""

    pad: Rect
    frame: Rect
    #: Whether the frame's axes are drawn for the ROOT 6 objects of the pad.
    axes: bool = False

    def place(self, on_frame: bool) -> Rect:
        """The rectangle a primitive's lengths are fractions of."""
        return self.frame if on_frame else self.pad


def _span(part: Any, span: float) -> float:
    """``part`` of ``span`` in pixels: the fractions of it and the pixels, summed."""
    made = length(part)
    return (made.normal + made.user) * span + made.pixel


def _at(where: Any, rect: Rect) -> tuple[float, float]:
    """Where ``where``, a position on ``rect``, falls in the image: on a whole pixel.

    ROOT's page rounds each length to a pixel, a half upwards, and counts a height from the
    top; so a fan of lines ends where the pixels are, not evenly round its circle.
    """
    found = position(where)
    across = math.floor(_span(found.x, rect.width) + 0.5)
    down = math.floor(rect.height - _span(found.y, rect.height) + 0.5)
    return rect.x + across, rect.top - down


def _rgba(colour: Any) -> tuple[float, float, float, float]:
    """A colour as matplotlib takes it, its opacity out of 255."""
    red, green, blue, alpha = _made(colour).rgba
    return red / 255.0, green / 255.0, blue / 255.0, alpha / 255.0


def _hex(colour: Any) -> str:
    """A colour as ``#rrggbb``, for what matplotlib takes one string for."""
    return "#" + _made(colour).AsHex()


def _alpha(colour: Any) -> float:
    return _made(colour).rgba[3] / 255.0


def _made(colour: Any) -> RColor:
    """A colour, from one or from the name a browser knows."""
    return colour if isinstance(colour, RColor) else RColor(str(colour))


def _size(text: RAttrText, height: float) -> float:
    """A font size in pixels: a fraction of ``height`` below one, pixels above it."""
    wanted = float(text.size)
    return wanted * height if 0.0 < wanted < 1.0 else wanted


def _marker_size(marker: RAttrMarker, height: float) -> float:
    """A marker's size in pixels, read as a text's size is."""
    made = RAttrText()
    made.size = marker.size
    return _size(made, height)


def _wide(line: RAttrLine) -> float:
    """A line's width in pixels. ROOT's page draws one of no width a pixel wide, and one of
    style ``kNone`` solid, so a border told to be neither drawn nor wide is there all the same."""
    return float(line.width) or 1.0


def _dashes(line: RAttrLine) -> Any:
    """A line's dashes as matplotlib takes them, which counts them in the line's widths."""
    pattern = DASHES.get(int(line.style))
    return (0, tuple(part / _wide(line) for part in pattern)) if pattern else "-"


def _hatch(fill: RAttrFill) -> str | None:
    """The hatch one of ROOT's fill styles draws, or None where it fills solid or not at all."""
    style = int(fill.style)
    return HATCHES[(style - 3001) % len(HATCHES)] if style >= 3001 else None


def _points(axes: Any, pixels: float) -> float:
    """A length in pixels in matplotlib's points, on the figure ``axes`` are on."""
    return pixels * DPI / float(axes.figure.dpi)


def _box(axes: Any, rect: Rect, border: RAttrBorder | None, fill: RAttrFill) -> None:
    """``rect`` drawn as ROOT 7 draws a box: its fill - a hatching or a colour - then its
    border, which a legend's sample has none of."""
    from matplotlib.patches import FancyBboxPatch

    rounded = max(float(border.rx), float(border.ry)) if border else 0.0
    corner = f"round,pad=0,rounding_size={rounded:g}" if rounded else "square,pad=0"

    def patch(**style: Any) -> Any:
        return FancyBboxPatch((rect.x, rect.y), rect.width, rect.height, boxstyle=corner,
                              mutation_aspect=1.0, snap=False, **style)  # fmt: skip

    if int(fill.style) != int(RAttrFill.kHollow):
        hatch = _hatch(fill)
        axes.add_patch(patch(facecolor="none" if hatch else _rgba(fill.color),
                             edgecolor=_rgba(fill.color), linewidth=0.0, hatch=hatch))  # fmt: skip
    if border:
        axes.add_patch(patch(facecolor="none", edgecolor=_rgba(border.color),
                             linewidth=_points(axes, _wide(border)),
                             linestyle=_dashes(border)))  # fmt: skip


def _family(font: Any) -> str | None:
    """The family a text is drawn in: its own, or the Arial ROOT's page writes in where none is
    given - by whichever name this machine has it, and matplotlib's own face where it has none."""
    from matplotlib.font_manager import fontManager

    installed = {face.name for face in fontManager.ttflist}
    return font.family or next((name for name in SANS if name in installed), None)


def _write(axes: Any, at: tuple[float, float], content: str, text: RAttrText,
           height: float, vertical: str | None = None) -> None:  # fmt: skip
    """``content`` written at ``at`` in the attributes' font, ``height`` being the pad's."""
    font = text.font
    horizontal, placed = ALIGNS.get(int(text.align), ("center", "center"))
    size, turned = _size(text, height), math.radians(float(text.angle))
    under = round(BASELINES[vertical or placed] * size)
    axes.text(
        at[0] + under * math.sin(turned), at[1] - under * math.cos(turned), content,
        ha=horizontal, va="baseline", fontsize=_points(axes, size),
        color=_hex(text.color), alpha=_alpha(text.color), rotation=float(text.angle),
        rotation_mode="anchor", fontfamily=_family(font), fontstyle=font.style or None,
        fontweight=font.weight or None,
    )  # fmt: skip


def _stroke(axes: Any, start: tuple[float, float], end: tuple[float, float],
            line: RAttrLine) -> None:  # fmt: skip
    """The line from ``start`` to ``end``.

    It is not moved onto the pixels' middles: a page draws a level line along the edge
    between two rows of pixels, half on each.
    """
    axes.plot([start[0], end[0]], [start[1], end[1]], color=_hex(line.color),
              alpha=_alpha(line.color), linestyle=_dashes(line),
              linewidth=_points(axes, _wide(line)),
              solid_capstyle="butt", snap=False)  # fmt: skip


def _spot(axes: Any, at: tuple[float, float], marker: RAttrMarker, height: float) -> None:
    """A marker at ``at``, sized as a text is."""
    made = _rgba(marker.color)
    axes.plot([at[0]], [at[1]], marker=MARKERS.get(int(marker.style), "o"),
              markersize=_points(axes, _marker_size(marker, height)),
              markerfacecolor=made,
              markeredgecolor=made, linestyle="None")  # fmt: skip


def _paved(pave: RPave, site: Site) -> Rect:
    """The rectangle a pave takes: its size from the corner of the frame it is bound to."""
    pad = site.pad
    width, height = _span(pave.width, pad.width), _span(pave.height, pad.height)
    across, up = _span(pave.offsetX, pad.width), _span(pave.offsetY, pad.height)
    corner = site.place(pave.onFrame)
    corner = Rect(corner.x, corner.y, corner.width, corner.height)
    left = int(pave.corner) in (1, 3)
    x = corner.x + across if left else corner.x + corner.width - across - width
    y = corner.y + up if int(pave.corner) in (3, 4) else corner.y + corner.height - up - height
    return Rect(x, y, width, height)


def _inset(rect: Rect, margins: Any) -> Rect:
    """The frame inside a pad: ``rect`` less the margins the frame leaves, or the style's where
    it was given none."""
    from ..graphics.style import gStyle

    def left_at(side: str, span: float) -> float:
        given = getattr(margins, side)
        if isinstance(given, Unset):
            given = getattr(gStyle, f"GetPad{side.capitalize()}Margin")()
        return _span(given, span)

    left, right = left_at("left", rect.width), left_at("right", rect.width)
    bottom, top = left_at("bottom", rect.height), left_at("top", rect.height)
    return Rect(rect.x + left, rect.y + bottom, rect.width - left - right,
                rect.height - bottom - top)  # fmt: skip


def _rectangle(p1: Any, p2: Any, rect: Rect) -> Rect:
    """The box two corners make, whichever way round they were given."""
    first, second = _at(p1, rect), _at(p2, rect)
    return Rect(min(first[0], second[0]), min(first[1], second[1]),
                abs(second[0] - first[0]), abs(second[1] - first[1]))  # fmt: skip


def _frame(axes: Any, item: RFrame, site: Site, skipped: list[str]) -> None:
    """The pad's frame: its fill, its border, and - unless ROOT 6's painters draw them, for the
    objects of its pad - not the axes it would carry."""
    _box(axes, site.frame, item.border, item.fill)
    if not site.axes and (item.drawAxes or item.gridX or item.gridY):
        skipped.append("the frame's axes")


def _line(axes: Any, item: RLine, site: Site, skipped: list[str]) -> None:
    place = site.place(item.onFrame)
    _stroke(axes, _at(item.p1, place), _at(item.p2, place), item.line)


def _box_drawn(axes: Any, item: RBox, site: Site, skipped: list[str]) -> None:
    place = site.place(item.onFrame)
    _box(axes, _rectangle(item.p1, item.p2, place), item.border, item.fill)


def _formulas(walked: list[tuple[Any, Site]]) -> list[Formula]:
    """The texts with ``TLatex``'s markup in them, for ROOT 6's painter to lay out."""
    return [
        Formula(item.content, _at(item.pos, site.place(item.onFrame)),
                _size(item.text, site.pad.height), item.text)
        for pad, site in walked for item in pad.GetPrimitives()
        if isinstance(item, RText) and is_formula(item.content)
    ]  # fmt: skip


def _text(axes: Any, item: RText, site: Site, skipped: list[str]) -> None:
    if is_formula(item.content):
        return  # drawn by ROOT 6's painter
    _write(axes, _at(item.pos, site.place(item.onFrame)), item.content, item.text,
           site.pad.height)  # fmt: skip


def _marker(axes: Any, item: RMarker, site: Site, skipped: list[str]) -> None:
    _spot(axes, _at(item.p, site.place(item.onFrame)), item.marker, site.pad.height)


def _pave(axes: Any, item: RPave, site: Site, skipped: list[str]) -> None:
    _box(axes, _paved(item, site), item.border, item.fill)


def _rows(item: RPave, site: Site) -> tuple[float, float]:
    """A pave's font size, and the height of the row each of its lines takes."""
    size = _size(item.text, site.pad.height)
    return size, size * 1.5


def _pave_text(axes: Any, item: RPaveText, site: Site, skipped: list[str]) -> None:
    """A pave's lines, one a row, from the top of its box down."""
    _pave(axes, item, site, skipped)
    box = _paved(item, site)
    _, row = _rows(item, site)
    top, across = box.top, box.x + box.width * 0.04
    for number, line in enumerate(item.lines):
        _write(axes, (across, top - row * (number + 0.5)), str(line), item.text,
               site.pad.height, "center")  # fmt: skip


def _sample(entry: RLegendEntry) -> tuple[RAttrLine, RAttrFill, RAttrMarker]:
    """The attributes an entry's sample is drawn with, taken from the drawable it names."""
    if isinstance(entry.drawable, TObjectDrawable) and holds(entry.drawable):
        return sample_of(entry.drawable)
    found = [getattr(entry.drawable, name, None) for name in ("line", "fill", "marker")]
    defaults = (RAttrLine(), RAttrFill(), RAttrMarker())
    return tuple(held if isinstance(held, type(made)) else made  # type: ignore[return-value]
                 for held, made in zip(found, defaults, strict=True))  # fmt: skip


def _sample_drawn(axes: Any, entry: RLegendEntry, row: Rect) -> None:
    """An entry's sample, a quarter of the legend wide: its fill, then its line and the bar of
    its error, then its marker, as its options ask."""
    line, fill, marker = _sample(entry)
    start = row.x + row.width * MARGIN
    end = start + row.width / 4.0
    if entry.fill:
        _box(axes, Rect(start, row.y + row.height * 0.1, end - start, row.height * 0.8),
             None, fill)  # fmt: skip
    seen = line.width or not holds(entry.drawable)  # a ROOT 6 line of no width is not drawn
    if entry.line and seen:
        _stroke(axes, (start, row.middle), (end, row.middle), line)
    if entry.error and seen:
        across = (start + end) / 2.0
        _stroke(axes, (across, row.middle - row.height * 0.3),
                (across, row.middle + row.height * 0.3), line)  # fmt: skip
    if entry.marker:
        _spot(axes, ((start + end) / 2.0, row.middle), marker, row.height * 0.6)


def _label(axes: Any, item: RLegend, label: str, room: Rect, size: float) -> None:
    """``label`` in its room of a row, ``size`` pixels tall, at the end of it the legend's text
    attributes align it to."""
    horizontal = ALIGNS.get(int(item.text.align), ("center", "center"))[0]
    across = {"left": 0.0, "right": 1.0}.get(horizontal, 0.5)
    written = copy.copy(item.text)
    written.size = size
    _write(axes, (room.x + room.width * across, room.middle), label, written, 0.0, "center")


def _fitted(item: RLegend, rooms: list[tuple[str, Rect]]) -> float:
    """How tall a legend's text is: what fits its longest label in its room with a twentieth
    to spare, whatever size its attributes say.

    ROOT's page starts from a row's height over 1.2 and leaves that as it is while the labels
    are within a twentieth of their rooms, or else divides it by how far from them they are.
    """
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import text_to_path

    font = item.text.font
    size = rooms[0][1].height / 1.2
    face = FontProperties(family=_family(font), style=font.style or None,
                          weight=font.weight or None, size=size)  # fmt: skip
    boxes = [(text_to_path.get_text_width_height_descent(label, face, False)[0], room)
             for label, room in rooms if label.strip()]  # fmt: skip
    filled = max((max(SPARE * width / room.width, LINE * size / room.height)
                  for width, room in boxes), default=1.0)  # fmt: skip
    return size if 0.95 <= filled <= 1.05 else max(float(math.floor(size / filled)), 1.0)


def _legend(axes: Any, item: RLegend, site: Site, skipped: list[str]) -> None:
    """The legend: its box, shared evenly between its title and its entries, each a sample and
    a label."""
    _pave(axes, item, site, skipped)
    box = _paved(item, site)
    titled = 1 if item.title else 0
    row = box.height / max(titled + len(item.entries), 1)
    rows = [Rect(box.x, box.top - row * (n + 1), box.width, row)
            for n in range(titled + len(item.entries))]  # fmt: skip
    margin = box.width * MARGIN
    rooms = [(str(item.title), Rect(box.x + margin, rows[0].y, box.width - 2 * margin, row))
             ] if titled else []  # fmt: skip
    for entry, place in zip(item.entries, rows[titled:], strict=True):
        _sample_drawn(axes, entry, place)
        rooms.append((entry.GetLabel(), Rect(box.x + 2 * margin + box.width / 4.0, place.y,
                                             0.75 * box.width - 3 * margin, row)))  # fmt: skip
    if rooms:
        size = _fitted(item, rooms)
        for label, room in rooms:
            _label(axes, item, label, room, size)


def _title(axes: Any, item: RFrameTitle, site: Site, skipped: list[str]) -> None:
    """The title above a frame, ``margin`` above it, written in its own text attributes."""
    above = site.frame.top + _span(item.margin, site.frame.height)
    _write(axes, (site.frame.x + site.frame.width / 2.0, above), item.content, item.text,
           site.pad.height, "bottom")  # fmt: skip


def _axis_labels(axes: Any, item: RAxisDrawable, start: tuple[float, float],
                 end: tuple[float, float], height: float) -> None:  # fmt: skip
    """A label per unit of the axis, centred on its stretch of the line."""
    labels: list[str] = item.labels or [str(n) for n in range(int(item.axis.max) + 1)]
    if item.axis.labels.hide or not labels:
        return
    count = len(labels)
    step = ((end[0] - start[0]) / count, (end[1] - start[1]) / count)
    for number, label in enumerate(labels):
        middle = (start[0] + step[0] * (number + 0.5), start[1] + step[1] * (number + 0.5))
        _write(axes, middle, label, item.axis.labels, height)


def _axis_drawn(axes: Any, item: RAxisDrawable, site: Site, skipped: list[str]) -> None:
    """``RAxisDrawable``: its line, and a label at each unit along it unless they are hidden."""
    start = _at(item.pos, site.place(item.onFrame))
    across = site.pad.height if item.vertical else site.pad.width
    reach = _span(item.length, across)
    end = (start[0], start[1] + reach) if item.vertical else (start[0] + reach, start[1])
    _stroke(axes, start, end, item.axis.line)
    _axis_labels(axes, item, start, end, site.pad.height)


#: How each primitive is drawn, the more particular class before the one it inherits.
DRAWERS: tuple[tuple[type, Callable[..., None]], ...] = (
    (RLegend, _legend), (RPaveText, _pave_text), (RPave, _pave),
    (RBox, _box_drawn), (RLine, _line), (RMarker, _marker), (RText, _text),
    (RFrameTitle, _title), (RAxisDrawable, _axis_drawn), (RFrame, _frame),
)  # fmt: skip


def _draw(axes: Any, item: Primitive, site: Site, skipped: list[str]) -> None:
    """``item`` drawn where ROOT 7 puts it, or named as what the picture leaves out."""
    for kind, drawer in DRAWERS:
        if isinstance(item, kind):
            drawer(axes, item, site, skipped)
            return
    skipped.append(type(item).__name__)


def _pad_rect(pad: Any, rect: Rect) -> Rect:
    """Where a sub-pad sits and how big it is, on the pad that holds it: its ``pos`` is how far
    its top left corner is from that pad's, unlike every other primitive's."""
    width, height = _span(pad.size.x, rect.width), _span(pad.size.y, rect.height)
    across, down = _span(pad.pos.x, rect.width), _span(pad.pos.y, rect.height)
    return Rect(rect.x + across, rect.top - down - height, width, height)


def _walk(pad: Any, rect: Rect) -> Iterator[tuple[Any, Site]]:
    """A pad and every pad within it, each with where it is and where its frame is."""
    frame = pad.GetFrame()
    axes = any(holds(item) for item in pad.GetPrimitives())
    yield pad, Site(rect, rect if frame is None else _inset(rect, frame.margins), axes)
    for item in pad.GetPrimitives():
        if isinstance(item, RPad):
            yield from _walk(item, _pad_rect(item, rect))


def _margins(site: Site) -> tuple[float, float, float, float]:
    """What a pad's frame leaves at its left, right, bottom and top, as fractions of the pad."""
    pad, frame, _ = site
    return ((frame.x - pad.x) / pad.width,
            (pad.x + pad.width - frame.x - frame.width) / pad.width,
            (frame.y - pad.y) / pad.height, (pad.top - frame.top) / pad.height)  # fmt: skip


def _held(walked: list[tuple[Any, Site]], width: float, height: float) -> list[Held]:
    """The pads that hold ROOT 6 objects, as ROOT 6's painters are given them."""
    found = [(pad, site, [i for i in pad.GetPrimitives() if holds(i)]) for pad, site in walked]
    return [
        Held((site.pad.x / width, site.pad.y / height, site.pad.width / width,
              site.pad.height / height),
             None if pad.GetFrame() is None else _margins(site), pad.GetFrame(), items)
        for pad, site, items in found if items
    ]  # fmt: skip


def _draw_pad(layers: tuple[Any, Any], pad: Any, site: Site, skipped: list[str]) -> None:
    """A pad's own primitives, in the order it drew them: on the axes under the ROOT 6 objects
    until the first of those, and from then on over them."""
    axes = layers[0]
    for item in pad.GetPrimitives():
        if isinstance(item, TObjectDrawable):  # drawn already, or the style it is drawn in
            axes = layers[1] if holds(item) else axes
        elif not isinstance(item, RPad):
            _draw(axes, item, site, skipped)


def _sheet(figure: Any, width: float, height: float, above: int) -> Any:
    """Axes over the whole figure, in its pixels from the bottom left."""
    axes = figure.add_axes((0.0, 0.0, 1.0, 1.0), zorder=above)
    axes.set_xlim(0, width)
    axes.set_ylim(0, height)
    axes.set_axis_off()
    return axes


def paint(canvas: Any) -> Any:
    """``canvas`` drawn on a new matplotlib figure, of the canvas's size."""
    try:
        from matplotlib.figure import Figure
    except ImportError:
        raise UnsupportedFeatureError(
            "making the image of a ROOT 7 canvas needs matplotlib, which is not installed: "
            "pip install matplotlib"
        ) from None
    width, height = canvas.GetSize()
    from matplotlib import rc_context

    with rc_context({"hatch.linewidth": 0.4}):  # ROOT's hatchings are lines, not slabs
        skipped: list[str] = []
        walked = list(_walk(canvas, Rect(0.0, 0.0, float(width), float(height))))
        held = _held(walked, float(width), float(height))
        formulas = _formulas(walked)
        dots = float(styles.DPI) if held or formulas else DPI
        figure = Figure(figsize=(styles.inches(width, dots), styles.inches(height, dots)), dpi=dots)
        figure.set_facecolor("white")
        if held:  # first, as ROOT 6's painters put all a figure has on whole pixels
            paint_objects(figure, (width, height), held)
        if formulas:
            paint_formulas(figure, (width, height), formulas)
        layers = (_sheet(figure, width, height, -1), _sheet(figure, width, height, 1))
        for pad, site in walked:
            _draw_pad(layers, pad, site, skipped)
    if skipped:
        named = ", ".join(dict.fromkeys(skipped))
        message("Warning", "RCanvas::SaveAs", "canvas %s holds %d things this does not draw, "
                "which are left out of its image: %s", canvas.GetTitle(), len(skipped), named)
    return figure


def save(canvas: Any, filename: Any) -> int:
    """``canvas`` written to ``filename`` in the format its suffix names, as its size in bytes."""
    figure = paint(canvas)
    from matplotlib import rc_context

    with rc_context({"text.hinting": "no_hinting"}):  # text is drawn when saved, as a page's is
        figure.savefig(str(filename), dpi=figure.dpi, facecolor=figure.get_facecolor())
    return os.path.getsize(str(filename))
