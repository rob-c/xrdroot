"""The simple drawing classes: text, lines, arrows, boxes, ellipses and markers.

Each is placed in the units of the pad's axes unless it says otherwise:
text, a line or a marker by a bit of its ``fBits`` (``SetNDC``), and never a
box or an ellipse, which ROOT only ever places in the axes' units. None of
them is clipped to the frame - ROOT clips them to the pad, which the figure
does anyway.
"""

from __future__ import annotations

import math
from functools import cache
from typing import Any

import numpy as np

from .latex import paint_latex
from .model import Primitive, lookup
from .scene import Scene
from .text import glyphs, pixel_size

__all__ = ["SHAPES", "canvas_point", "write"]

#: The points an ellipse's outline is drawn with, round a whole turn.
ELLIPSE_POINTS = 181
#: How long an arrow's head is when ``fArrowSize`` was never set, as a fraction of the pad.
ARROW_SIZE = 0.05
#: How much bigger than ``fArrowSize`` of the pad's height matplotlib's arrow must be
#: scaled for its head to be as long as ``TArrow::PaintArrowNDC`` draws one.
HEAD = 3.0


def canvas_points(scene: Scene, xs: Any, ys: Any, ndc: bool) -> np.ndarray[Any, Any]:
    """:func:`canvas_point` of many points at once, as rows of the canvas's pixels."""
    points = np.column_stack([np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)])
    if not ndc and len(points):
        points = scene.ndc.inverted().transform(scene.ax.transData.transform(points))
    x, y, w, h = scene.box
    width, height = scene.canvas
    return np.column_stack([(x + points[:, 0] * w) * width, (1 - y - points[:, 1] * h) * height])


def canvas_point(scene: Scene, x: float, y: float, ndc: bool) -> tuple[float, float]:
    """A point of the pad - in NDC, or in its axes' units - as the canvas's pixel."""
    u, v = (x, y) if ndc else scene.to_ndc(x, y)
    return scene.pixel(u, v)


def write(scene: Scene, text: str, at: tuple[float, float], attributes: dict[str, Any],
          latex: bool = True) -> None:  # fmt: skip
    """``text`` at canvas pixel ``at``: a ``TLatex``'s formula, or a ``TText``'s string as it is."""
    if latex:
        paint_latex(scene, text, at, attributes)
        return
    font = int(attributes["font"])
    size = pixel_size(scene, float(attributes["size"]), font)
    glyphs(scene, text, at, font, size, scene.colors.rgb(attributes["color"]),
           int(attributes["align"]), float(attributes["angle"]))  # fmt: skip


def _text(scene: Scene, prim: Primitive, latex: bool) -> None:
    """A ``TText`` or ``TLatex`` at ``(fX, fY)``, in NDC or the axes' units as its bit says."""
    at = canvas_point(scene, float(prim.get("fX", 0.0)), float(prim.get("fY", 0.0)), prim.ndc)
    write(scene, str(prim.get("fTitle", "")), at, scene.attributes(prim), latex)


def text(scene: Scene, prim: Primitive, _option: str) -> None:
    """A ``TText``: the string as it is."""
    _text(scene, prim, latex=False)


def latex(scene: Scene, prim: Primitive, _option: str) -> None:
    """A ``TLatex``: the string, with ROOT's ``#`` mathematics translated."""
    _text(scene, prim, latex=True)


def _ends(prim: Primitive) -> tuple[list[float], list[float]]:
    """A line's, arrow's or box's two ends: ``fX1`` and ``fX2``, and ``fY1`` and ``fY2``."""
    return (
        [float(prim.get("fX1", 0.0)), float(prim.get("fX2", 0.0))],
        [float(prim.get("fY1", 0.0)), float(prim.get("fY2", 0.0))],
    )


def _line_of(scene: Scene, prim: Any, points: list[tuple[float, float]], style: Any = None) -> None:
    """A line through canvas ``points`` in ``prim``'s colour, width and style (or ``style``)."""
    from .raster import add_line

    width = int(lookup(prim, "fLineWidth", 1) or 0)
    if width > 0:
        chosen = lookup(prim, "fLineStyle", 1) if style is None else style
        add_line(scene, points, scene.colors.stroke(lookup(prim, "fLineColor", 1)), width, chosen)


def line(scene: Scene, prim: Primitive, _option: str) -> None:
    """A ``TLine``, from ``(fX1, fY1)`` to ``(fX2, fY2)``."""
    xs, ys = _ends(prim)
    _line_of(
        scene, prim, [canvas_point(scene, x, y, prim.ndc) for x, y in zip(xs, ys, strict=False)]
    )


def _head(tip: tuple[float, float], along: tuple[float, float], length: float,
          half: float) -> list[tuple[float, float]]:  # fmt: skip
    """An arrow's head at ``tip``, pointing along ``along``: its two back corners about the tip."""
    (x, y), (cos, sin) = tip, along
    return [(x - length * cos - sin * half, y - length * sin + cos * half), (x, y),
            (x - length * cos + sin * half, y - length * sin - cos * half)]  # fmt: skip


def _fill_head(scene: Scene, prim: Primitive, corners: list[tuple[float, float]]) -> None:
    """A closed head's inside, in the arrow's fill colour; ROOT leaves it empty for colour 0."""
    from matplotlib.patches import Polygon

    if not int(lookup(prim, "fFillColor", 0) or 0):
        return
    colour = scene.colors.rgb(lookup(prim, "fFillColor", 0))
    scene.ax.add_artist(Polygon([(x, y) for x, y in corners], closed=True, transform=scene.display,
                                clip_on=False, zorder=scene.layer(), linewidth=0.0,
                                edgecolor="none", facecolor=colour))  # fmt: skip


def _heads(scene: Scene, prim: Primitive, option: str, ends: tuple[Any, Any],
           sizes: tuple[float, float]) -> None:  # fmt: skip
    """``TArrow::PaintArrow``'s heads: an open ``>``, or a ``|>`` filled and outlined."""
    (start, end), (length, half) = ends, sizes
    dx, dy = end[0] - start[0], end[1] - start[1]
    span = math.hypot(dx, dy) or 1.0
    cos, sin = dx / span, dy / span
    tips = _tips(start, end, option, (cos * length / 2, sin * length / 2))
    for mark, closed, tip, sign in ((">", "|>", tips[0], 1.0), ("<", "<|", tips[1], -1.0)):
        if mark not in option:
            continue
        corners = _head(tip, (sign * cos, sign * sin), length, half)
        if closed in option:
            _fill_head(scene, prim, corners)
            corners = corners + corners[:1]
        _line_of(scene, prim, corners, 1)


Point2 = tuple[float, float]


def _tips(start: Point2, end: Point2, option: str, half_head: Point2) -> tuple[Point2, Point2]:
    """Where the heads' tips are: at the ends, or half a head past the middle for ``->-``."""
    middle = (0.5 * (start[0] + end[0]), 0.5 * (start[1] + end[1]))
    ahead, behind = end, start
    if "->-" in option or "-|>-" in option:
        ahead = (middle[0] + half_head[0], middle[1] + half_head[1])
    if "-<-" in option or "-<|-" in option:
        behind = (middle[0] - half_head[0], middle[1] - half_head[1])
    return ahead, behind


def _bars(start: tuple[float, float], end: tuple[float, float], option: str,
          half: float) -> tuple[str, list[list[tuple[float, float]]]]:  # fmt: skip
    """``|-`` and ``-|``: a bar across the start or the end, and the option with the bar read."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    span = math.hypot(dx, dy) or 1.0
    across = (dy / span * half, -dx / span * half)
    bars = []
    if option.startswith("|-"):
        bars.append([(start[0] - across[0], start[1] - across[1]),
                     (start[0] + across[0], start[1] + across[1])])  # fmt: skip
        option = " " + option[1:]
    if option.endswith("-|"):
        bars.append([(end[0] - across[0], end[1] - across[1]),
                     (end[0] + across[0], end[1] + across[1])])  # fmt: skip
        option = option[:-1] + " "
    return option, bars


def arrow(scene: Scene, prim: Primitive, option: str) -> None:
    """``TArrow::PaintArrow``: the shaft, then a head at either end or both, by its ``fOption``.

    ROOT sizes the head in units of the canvas's longer side: ``0.7`` of
    ``fArrowSize`` long, as wide as ``fAngle`` (60 degrees unless set) opens.
    The option the arrow was drawn with, if it was given one, stands before its own.
    """
    xs, ys = _ends(prim)
    start, end = (canvas_point(scene, x, y, prim.ndc) for x, y in zip(xs, ys, strict=False))
    length, half = _head_size(scene, prim)
    shape, bars = _bars(start, end, str(option or prim.get("fOption", "") or ""), half)
    for bar in bars:
        _line_of(scene, prim, bar)
    _line_of(scene, prim, _shaft(start, end, shape, length))
    _heads(scene, prim, shape, (start, end), (length, half))


def _head_size(scene: Scene, prim: Primitive) -> tuple[float, float]:
    """How long an arrow's head is, and how far either side of the shaft its back corners are."""
    size = float(prim.get("fArrowSize", 0.0) or 0.0) or ARROW_SIZE
    length = 0.7 * size * max(scene.canvas)
    return length, length * math.tan(math.pi * float(prim.get("fAngle", 60.0) or 60.0) / 360)


def _shaft(start: tuple[float, float], end: tuple[float, float], option: str,
           length: float) -> list[tuple[float, float]]:  # fmt: skip
    """An arrow's shaft: it stops where a closed head begins, unless that head is mid-way."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    span = math.hypot(dx, dy) or 1.0
    shaft_start, shaft_end = start, end
    if "|>" in option and "-|>-" not in option:
        shaft_end = (end[0] - dx / span * length, end[1] - dy / span * length)
    if "<|" in option and "-<|-" not in option:
        shaft_start = (start[0] + dx / span * length, start[1] + dy / span * length)
    return [shaft_start, shaft_end]


def patch_style(scene: Scene, prim: Any, outline: bool = True) -> dict[str, Any]:
    """The keywords a filled shape is drawn with: its fill, and its outline if it has one."""
    style = scene.line(prim)
    filled = scene.fill(prim)
    made: dict[str, Any] = {
        "facecolor": "none",
        "edgecolor": style["color"] if outline else "none",
        "linewidth": style["linewidth"] if outline else 0.0,
        "linestyle": style["linestyle"],
    }
    if filled is not None:
        made["facecolor"] = filled["facecolor"]
        if filled["hatch"]:
            made["hatch"] = filled["hatch"]
            made[_hatch_colour()] = filled["hatchcolor"]
    return made


def _filled(scene: Scene, prim: Any, patch: Any) -> None:
    """``patch`` onto the axes, and shaded over if its fill colour is a gradient."""
    from .gradient import shade

    scene.ax.add_artist(patch)
    shade(scene, patch, lookup(prim, "fFillColor", 0))


@cache
def _hatch_colour() -> str:
    """The keyword a hatch takes its colour from in this matplotlib.

    ``hatchcolor`` came in matplotlib 3.10; before it a hatch is drawn in the
    patch's edge colour, which is where ROOT's fill colour goes instead. Asked
    when a patch is drawn rather than when this module is imported: importing
    matplotlib to answer it would cost every command a quarter of a second to
    learn something only a hatched fill needs.
    """
    try:
        from matplotlib.patches import Patch
    except ImportError:
        return "hatchcolor"
    return "hatchcolor" if hasattr(Patch, "set_hatchcolor") else "edgecolor"


def box(scene: Scene, prim: Primitive, option: str) -> None:
    """A ``TBox``, filled and outlined as its attributes say - outlined over its fill too
    when painted with ``l``, as ``TPad::PaintBox`` draws it then."""
    from matplotlib.patches import Rectangle

    xs, ys = _ends(prim)
    outlined = scene.fill(prim) is None or str(option)[:1].lower() == "l"
    _filled(scene, prim, Rectangle(
        (min(xs), min(ys)), abs(xs[1] - xs[0]), abs(ys[1] - ys[0]), transform=scene.ax.transData,
        clip_on=False, zorder=scene.layer(), **patch_style(scene, prim, outline=outlined),
    ))  # fmt: skip


def _outline(prim: Primitive) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """The points round an ellipse, or round the slice of one it is limited to."""
    low, high = float(prim.get("fPhimin", 0.0)), float(prim.get("fPhimax", 360.0))
    turn = np.radians(np.linspace(low, high, ELLIPSE_POINTS))
    across, up = (
        float(prim.get("fR1", 0.0)) * np.cos(turn),
        float(prim.get("fR2", 0.0)) * np.sin(turn),
    )
    tilt = math.radians(float(prim.get("fTheta", 0.0)))
    xs = across * math.cos(tilt) - up * math.sin(tilt)
    ys = across * math.sin(tilt) + up * math.cos(tilt)
    if high - low < 360.0:
        xs, ys = np.append(xs, 0.0), np.append(ys, 0.0)  # a slice closes on its centre
    return xs + float(prim.get("fX1", 0.0)), ys + float(prim.get("fY1", 0.0))


def ellipse(scene: Scene, prim: Primitive, _option: str) -> None:
    """A ``TEllipse``: radii, a tilt, and the angles it runs between."""
    from matplotlib.patches import Polygon

    xs, ys = _outline(prim)
    _filled(scene, prim, Polygon(
        np.column_stack([xs, ys]), closed=True, transform=scene.ax.transData, clip_on=False,
        zorder=scene.layer(), **patch_style(scene, prim),
    ))  # fmt: skip


def marker(scene: Scene, prim: Primitive, _option: str) -> None:
    """A ``TMarker``: one marker, at ``(fX, fY)``."""
    from matplotlib.lines import Line2D

    scene.ax.add_artist(
        Line2D(
            [float(prim.get("fX", 0.0))],
            [float(prim.get("fY", 0.0))],
            linestyle="none",
            transform=scene.where(prim.ndc),
            clip_on=False,
            zorder=scene.layer(),
            **scene.marker(prim),
        )
    )


def _points(prim: Primitive) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """The ``fN`` points of a polyline or polymarker, ``fX`` and ``fY``."""
    count = int(prim.get("fN", 0) or 0)
    xs = np.asarray(_or_none(prim.get("fX")), dtype=float)[:count]
    ys = np.asarray(_or_none(prim.get("fY")), dtype=float)[:count]
    return xs, ys


def _or_none(values: Any) -> Any:
    """``values``, or no values where the file kept none."""
    return [] if values is None else values


def polyline(scene: Scene, prim: Primitive, option: str) -> None:
    """A ``TPolyLine``: its points joined, or an area when it is drawn with ``f``."""
    from matplotlib.patches import Polygon

    xs, ys = _points(prim)
    where = scene.where(prim.ndc)
    if "F" in (str(prim.get("fOption", "")) + option).upper():
        _filled(scene, prim, Polygon(
            np.column_stack([xs, ys]), closed=True, transform=where, clip_on=False,
            zorder=scene.layer(), **patch_style(scene, prim, outline=False),
        ))  # fmt: skip
        return
    # Its outline is whole pixels, as ``TImageDump`` draws a polyline - and a ``TLine``.
    _line_of(scene, prim, canvas_points(scene, xs, ys, prim.ndc))


def same_lines(prims: list[Primitive]) -> bool:
    """Whether ``prims`` are polylines - outlines, not areas - all of one line's colour, width
    and style, so that drawing them as one is drawing them one after another."""
    looks = {
        (*(lookup(prim, name, 1) for name in ("fLineColor", "fLineWidth", "fLineStyle")),
         prim.ndc, "F" in str(prim.get("fOption", "")).upper())
        for prim in prims
    }  # fmt: skip
    return len(looks) == 1 and not next(iter(looks))[4]


def polylines(scene: Scene, prims: list[Primitive]) -> None:
    """Polylines of one look, painted one after another: one artist holding every line, which
    lays each over the ones before as their own would."""
    from .raster import add_line

    first = prims[0]
    width = int(lookup(first, "fLineWidth", 1) or 0)
    if width <= 0:
        return
    lines = [canvas_points(scene, *_points(prim), prim.ndc) for prim in prims]
    colour = scene.colors.stroke(lookup(first, "fLineColor", 1))
    add_line(scene, lines, colour, width, lookup(first, "fLineStyle", 1), many=True)


def polymarker(scene: Scene, prim: Primitive, _option: str) -> None:
    """A ``TPolyMarker``: a marker at each of its points."""
    from matplotlib.lines import Line2D

    xs, ys = _points(prim)
    scene.ax.add_artist(
        Line2D(
            xs,
            ys,
            linestyle="none",
            transform=scene.where(prim.ndc),
            clip_on=False,
            zorder=scene.layer(),
            **scene.marker(prim),
        )
    )


def crown(scene: Scene, prim: Primitive, _option: str) -> None:
    """A ``TCrown``: the ring between two radii, or the slice of it between two angles."""
    from matplotlib.patches import Polygon

    turn = np.radians(
        np.linspace(float(prim.get("fPhimin", 0.0)), float(prim.get("fPhimax", 360.0)), 91)
    )
    inner, outer = float(prim.get("fR1", 0.0)), float(prim.get("fR2", 0.0))
    xs = np.concatenate([outer * np.cos(turn), inner * np.cos(turn[::-1])])
    ys = np.concatenate([outer * np.sin(turn), inner * np.sin(turn[::-1])])
    _filled(scene, prim, Polygon(
        np.column_stack([xs + float(prim.get("fX1", 0.0)), ys + float(prim.get("fY1", 0.0))]),
        closed=True, transform=scene.ax.transData, clip_on=False, zorder=scene.layer(),
        **patch_style(scene, prim),
    ))  # fmt: skip


#: How each of these classes draws.
SHAPES = {
    "TText": text,
    "TLatex": latex,
    "TLine": line,
    "TArrow": arrow,
    "TBox": box,
    "TWbox": box,
    "TEllipse": ellipse,
    "TArc": ellipse,
    "TCrown": crown,
    "TMarker": marker,
    "TPolyLine": polyline,
    "TPolyMarker": polymarker,
}
