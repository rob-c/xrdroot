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

What the picture cannot hold is named once, in a warning: a ROOT 6 object,
which ROOT 7 draws through ROOT 6's own painters, and a frame's axes.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from typing import Any, NamedTuple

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
)
from .kinds import RAttrBorder, RAttrFill, RAttrLine, RAttrMarker, RAttrText
from .lengths import length, position
from .pads import RFrame, RPad

__all__ = ["FORMATS", "Rect", "Site", "paint", "save"]

#: The figure's resolution: ROOT 7's lengths are pixels, matplotlib's points, and at
#: 72 to the inch a point is a pixel.
DPI = 72.0

#: The suffixes a canvas is written with.
FORMATS = frozenset({".png", ".jpg", ".jpeg", ".svg", ".pdf", ".eps", ".ps"})

#: ROOT's line styles, as matplotlib's dash patterns; the rest of ROOT's ten are
#: variations on the dash-dot.
DASHES = {1: "-", 2: (0, (6, 4)), 3: (0, (1, 3)), 4: (0, (6, 4, 1, 4))}

#: ROOT's hatches, for the fill styles 3001 to 3025.
HATCHES = ("/", "\\", "|", "-", "+", "x", "//", "\\\\", "||", "--", "++", "xx")

#: ROOT 7's marker styles, as matplotlib's.
MARKERS = {1: ".", 2: "+", 3: "*", 4: "o", 5: "x", 6: "s", 7: "o", 8: "*"}

#: ``RAttrText``'s alignments, as matplotlib places a text.
ALIGNS = {11: ("left", "bottom"), 12: ("left", "center"), 13: ("left", "top"),
          21: ("center", "bottom"), 22: ("center", "center"), 23: ("center", "top"),
          31: ("right", "bottom"), 32: ("right", "center"), 33: ("right", "top")}  # fmt: skip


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


def _lined(line: RAttrLine) -> bool:
    """Whether a line is drawn at all: ROOT's ``kNone`` and no width draw nothing."""
    return int(line.style) != 0 and float(line.width) > 0.0


def _dashes(line: RAttrLine) -> Any:
    return DASHES.get(int(line.style), DASHES[4])


def _hatch(fill: RAttrFill) -> str | None:
    """The hatch one of ROOT's fill styles draws, or None where it fills solid or not at all."""
    style = int(fill.style)
    return HATCHES[(style - 3001) % len(HATCHES)] if style >= 3001 else None


def _box(axes: Any, rect: Rect, border: RAttrBorder, fill: RAttrFill) -> None:
    """``rect`` drawn as ROOT 7 draws a box: its fill - a hatching or a colour - then its border."""
    from matplotlib.patches import FancyBboxPatch

    rounded = max(float(border.rx), float(border.ry))
    corner = f"round,pad=0,rounding_size={rounded:g}" if rounded else "square,pad=0"

    def patch(**style: Any) -> Any:
        return FancyBboxPatch((rect.x, rect.y), rect.width, rect.height, boxstyle=corner,
                              mutation_aspect=1.0, **style)  # fmt: skip

    if int(fill.style) != int(RAttrFill.kHollow):
        hatch = _hatch(fill)
        axes.add_patch(patch(facecolor="none" if hatch else _rgba(fill.color),
                             edgecolor=_rgba(fill.color), linewidth=0.0, hatch=hatch))  # fmt: skip
    if _lined(border):
        axes.add_patch(patch(facecolor="none", edgecolor=_rgba(border.color),
                             linewidth=float(border.width),
                             linestyle=_dashes(border)))  # fmt: skip


def _write(axes: Any, at: tuple[float, float], content: str, text: RAttrText,
           height: float, vertical: str | None = None) -> None:  # fmt: skip
    """``content`` written at ``at`` in the attributes' font, ``height`` being the pad's."""
    font = text.font
    horizontal, placed = ALIGNS.get(int(text.align), ("center", "center"))
    axes.text(
        at[0], at[1], content, ha=horizontal, va=vertical or placed, fontsize=_size(text, height),
        color=_hex(text.color), alpha=_alpha(text.color), rotation=float(text.angle),
        rotation_mode="anchor", fontfamily=font.family or None, fontstyle=font.style or None,
        fontweight=font.weight or None,
    )  # fmt: skip


def _stroke(axes: Any, start: tuple[float, float], end: tuple[float, float],
            line: RAttrLine) -> None:  # fmt: skip
    """The line from ``start`` to ``end``, or nothing where ROOT draws none.

    It is not moved onto the pixels' middles: a page draws a level line along the edge
    between two rows of pixels, half on each.
    """
    if not _lined(line):
        return
    axes.plot([start[0], end[0]], [start[1], end[1]], color=_hex(line.color),
              alpha=_alpha(line.color), linewidth=float(line.width), linestyle=_dashes(line),
              solid_capstyle="butt", snap=False)  # fmt: skip


def _spot(axes: Any, at: tuple[float, float], marker: RAttrMarker, height: float) -> None:
    """A marker at ``at``, sized as a text is."""
    made = _rgba(marker.color)
    axes.plot([at[0]], [at[1]], marker=MARKERS.get(int(marker.style), "o"),
              markersize=_marker_size(marker, height), markerfacecolor=made,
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
    """The frame inside a pad: ``rect`` less the margins the frame leaves."""
    left, right = _span(margins.left, rect.width), _span(margins.right, rect.width)
    bottom, top = _span(margins.bottom, rect.height), _span(margins.top, rect.height)
    return Rect(rect.x + left, rect.y + bottom, rect.width - left - right,
                rect.height - bottom - top)  # fmt: skip


def _rectangle(p1: Any, p2: Any, rect: Rect) -> Rect:
    """The box two corners make, whichever way round they were given."""
    first, second = _at(p1, rect), _at(p2, rect)
    return Rect(min(first[0], second[0]), min(first[1], second[1]),
                abs(second[0] - first[0]), abs(second[1] - first[1]))  # fmt: skip


def _frame(axes: Any, item: RFrame, site: Site, skipped: list[str]) -> None:
    """The pad's frame: its fill, its border, and - not drawn - the axes it would carry."""
    _box(axes, site.frame, item.border, item.fill)
    if item.drawAxes or item.gridX or item.gridY:
        skipped.append("the frame's axes")


def _line(axes: Any, item: RLine, site: Site, skipped: list[str]) -> None:
    place = site.place(item.onFrame)
    _stroke(axes, _at(item.p1, place), _at(item.p2, place), item.line)


def _box_drawn(axes: Any, item: RBox, site: Site, skipped: list[str]) -> None:
    place = site.place(item.onFrame)
    _box(axes, _rectangle(item.p1, item.p2, place), item.border, item.fill)


def _text(axes: Any, item: RText, site: Site, skipped: list[str]) -> None:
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
    found = [getattr(entry.drawable, name, None) for name in ("line", "fill", "marker")]
    defaults = (RAttrLine(), RAttrFill(), RAttrMarker())
    return tuple(held if isinstance(held, type(made)) else made  # type: ignore[return-value]
                 for held, made in zip(found, defaults, strict=True))  # fmt: skip


def _sample_drawn(axes: Any, entry: RLegendEntry, row: Rect) -> None:
    """An entry's sample: its fill, then its line, then its marker, as its options ask."""
    line, fill, marker = _sample(entry)
    start, end = row.x + row.width * 0.05, row.x + row.width * 0.25
    if entry.fill:
        _box(axes, Rect(start, row.middle - row.height * 0.3, end - start, row.height * 0.6),
             RAttrBorder(), fill)  # fmt: skip
    if entry.line:
        _stroke(axes, (start, row.middle), (end, row.middle), line)
    if entry.marker:
        _spot(axes, ((start + end) / 2.0, row.middle), marker, row.height * 0.6)


def _label(axes: Any, item: RLegend, entry: RLegendEntry, row: Rect, height: float) -> None:
    """An entry's label, placed across the row the way the legend's text attributes align it."""
    horizontal = ALIGNS.get(int(item.text.align), ("center", "center"))[0]
    across = {"left": 0.36, "right": 0.97}.get(horizontal, 0.65)
    _write(axes, (row.x + row.width * across, row.middle), entry.GetLabel(), item.text,
           height, "center")  # fmt: skip


def _legend(axes: Any, item: RLegend, site: Site, skipped: list[str]) -> None:
    """The legend: its box, its title, and a sample and a label for each entry."""
    _pave(axes, item, site, skipped)
    box = _paved(item, site)
    _, row = _rows(item, site)
    top = box.top - (row if item.title else 0.0)
    if item.title:
        _write(axes, (box.x + box.width / 2.0, box.top - row / 2.0), item.title, item.text,
               site.pad.height, "center")  # fmt: skip
    for number, entry in enumerate(item.entries):
        drawn = Rect(box.x, top - row * (number + 1), box.width, row)
        _sample_drawn(axes, entry, drawn)
        _label(axes, item, entry, drawn, site.pad.height)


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
    """Where a sub-pad sits and how big it is, on the pad that holds it."""
    x, y = _at(pad.pos, rect)
    return Rect(x, y, _span(pad.size.x, rect.width), _span(pad.size.y, rect.height))


def _draw_pad(axes: Any, pad: Any, rect: Rect, skipped: list[str]) -> None:
    """A pad's primitives, in the order it drew them, within ``rect``."""
    frame = pad.GetFrame()
    site = Site(rect, rect if frame is None else _inset(rect, frame.margins))
    for item in pad.GetPrimitives():
        if isinstance(item, RPad):  # a sub-pad, drawn where it sits
            _draw_pad(axes, item, _pad_rect(item, rect), skipped)
        else:
            _draw(axes, item, site, skipped)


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
        figure = Figure(figsize=(width / DPI, height / DPI), dpi=DPI)
        figure.set_facecolor("white")
        axes = figure.add_axes((0.0, 0.0, 1.0, 1.0))
        axes.set_xlim(0, width)
        axes.set_ylim(0, height)
        axes.set_axis_off()
        skipped: list[str] = []
        _draw_pad(axes, canvas, Rect(0.0, 0.0, float(width), float(height)), skipped)
    if skipped:
        named = ", ".join(dict.fromkeys(skipped))
        message("Warning", "RCanvas::SaveAs", "canvas %s holds %d things this does not draw, "
                "which are left out of its image: %s", canvas.GetTitle(), len(skipped), named)
    return figure


def save(canvas: Any, filename: Any) -> int:
    """``canvas`` written to ``filename`` in the format its suffix names, as its size in bytes."""
    figure = paint(canvas)
    figure.savefig(str(filename), dpi=DPI, facecolor=figure.get_facecolor())
    return os.path.getsize(str(filename))
