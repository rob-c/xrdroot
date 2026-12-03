"""One pad being drawn: where it is, and how its units become the figure's.

ROOT places everything a pad draws in one of two ways - in the units of its
axes, as a histogram's bins are, or in NDC, as fractions of the pad from its
bottom left corner, as a legend or a label usually is. A :class:`Scene`
carries both: the axes the pad's frame is, whose data transform is the
first, and a transform of its own for the second. It also turns ROOT's
attribute members into the keywords matplotlib draws with, since what
they mean - a text size a fraction of the pad, a line width in pixels -
depends on the pad they are drawn in.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from . import styles
from .colors import Colors
from .model import Pad, lookup

__all__ = ["Scene"]

#: The text size ROOT's own kit gives a ``TAttText`` that was never set.
TEXT_SIZE = 0.05
#: Where the drawing classes start stacking, above the data, and how far apart.
LAYERS, LAYER_STEP = 3.0, 0.001
#: The heights kept for the frame's outline and its axes, just above the data that owns
#: them: more than the ticks, labels and titles of three axes ever take.
FRAME_LAYERS = 2000


class Scene:
    """A pad on a figure, with its axes and the ways into them."""

    __slots__ = (
        "figure",
        "ax",
        "pad",
        "colors",
        "box",
        "pixels",
        "skipped",
        "owner",
        "ndc",
        "stats",
        "depth",
        "canvas",
        "whole",
        "display",
        "solid",
        "view3d",
        "shading",
        "frame_depth",
    )

    def __init__(
        self,
        figure: Any,
        pad: Pad,
        box: tuple[float, float, float, float],
        colors: Colors,
        canvas_pixels: tuple[float, float],
        skipped: list[str],
    ) -> None:
        from matplotlib.transforms import Affine2D

        self.figure = figure
        self.pad = pad
        self.colors = colors
        #: Where the pad is on the figure, as fractions: left, bottom, width, height.
        self.box = box
        #: How big the canvas is, in ROOT's pixels.
        self.canvas = (float(canvas_pixels[0]), float(canvas_pixels[1]))
        #: How big the pad is, in ROOT's pixels.
        self.pixels = (box[2] * canvas_pixels[0], box[3] * canvas_pixels[1])
        #: The pad's width and height in whole pixels, as ``XtoPixel(fX2)`` and
        #: ``YtoPixel(fY1)`` round them: what text is sized against.
        self.whole = (round(self.pixels[0]), round(self.pixels[1]))
        #: The classes met that this does not draw, for the warning at the end.
        self.skipped = skipped
        #: What drew the frame and its axes - the first histogram, or a graph drawn "A".
        self.owner: tuple[Any, str] | None = None
        self.ax: Any = None
        width, height = self.canvas
        #: Pad NDC into the figure's display, for what is placed by fractions.
        self.ndc = Affine2D().scale(box[2], box[3]).translate(box[0], box[1]) + figure.transFigure
        #: The canvas's pixels, ``y`` from the top, into the figure's display: where
        #: text is put, at the pixel's corner, as FreeType's bitmaps are.
        self.display = Affine2D().scale(1 / width, -1 / height).translate(0, 1) + figure.transFigure
        #: How many stats boxes the pad has drawn, which offsets each new one.
        self.stats = 0
        self.depth = 0
        #: Whether the pad drew its data in three dimensions, with a box and no frame.
        self.solid = False
        #: The view the pad's box was drawn through, and the pad's range it set: what is
        #: drawn in three dimensions on top of it is projected the same way.
        self.view3d: Any = None
        #: The fill colour of the data being painted, for its areas to be shaded by when it
        #: is a gradient; a picture's layers carry the colour resolved, not its index.
        self.shading: Any = None
        #: Where the frame's outline and axes are drawn: the heights kept for them just
        #: above the owner's data, or ``None`` until the owner has been painted.
        self.frame_depth: int | None = None

    def keep_frame(self, obj: Any) -> None:
        """Keep the heights the frame and its axes are drawn at, once ``obj`` - the pad's
        owner - has painted its data.

        ``THistPainter`` paints the frame and the axes as part of the histogram, before
        the stats box and the title it hangs on it, and the pad paints whatever comes
        after - a legend, a text - over all of them. The axes are drawn last here, once
        the pad's range is settled, so they are given heights from just after the data,
        below everything painted later, as ROOT's would be.
        """
        if self.frame_depth is None:
            self.raise_frame(obj)

    def raise_frame(self, obj: Any) -> None:
        """Keep the frame's heights here, over all drawn so far, when ``obj`` is the owner.

        Drawing the owner again with ``AXIS SAME`` - ``RooPlot::Draw`` ends so - repaints
        ROOT's axes over the curves and points drawn after the histogram, and still under
        anything drawn after that.
        """
        if self.owner is not None and self.owner[0] is obj:
            self.frame_depth = self.depth
            self.depth += FRAME_LAYERS

    @contextmanager
    def in_frame(self) -> Iterator[None]:
        """Draw at the heights kept for the frame, and carry on above everything after."""
        later = self.depth
        if self.frame_depth is not None:
            self.depth = self.frame_depth
        try:
            yield
        finally:
            self.depth = max(later, self.depth)

    def layer(self) -> float:
        """The next height to draw at, over everything drawn in the pad before.

        ROOT paints a pad's primitives in order, each over the last, so each
        drawing here stands a little above the one before it - and above the
        data, which matplotlib draws low down.
        """
        self.depth += 1
        return LAYERS + self.depth * LAYER_STEP

    # -- sizes ---------------------------------------------------------------

    @property
    def shorter(self) -> float:
        """The pad's shorter side in pixels, which ROOT sizes text against."""
        return min(self.pixels)

    def text_points(self, size: Any, font: Any = 42) -> float:
        """A ``fTextSize`` in points: pixels for a font of precision 3, else of the pad."""
        pixel_sized = styles.font(font)[3]
        size = float(size)
        return styles.points(size if pixel_sized else size * self.shorter)

    @property
    def height(self) -> float:
        """``TLatex::GetHeight``: the pad's shorter side in pixels, unrounded."""
        return min(self.pixels)

    def pixel(self, u: float, v: float) -> tuple[float, float]:
        """A point of the pad in NDC as the canvas's pixel, ``y`` from the top, unrounded."""
        x, y, w, h = self.box
        width, height = self.canvas
        return (x + u * w) * width, (1 - y - v * h) * height

    def to_ndc(self, x: float, y: float) -> tuple[float, float]:
        """A point in the pad's axes' units, as a fraction of the pad."""
        display = self.ax.transData.transform((x, y))
        u, v = self.ndc.inverted().transform(display)
        return float(u), float(v)

    def where(self, ndc: bool) -> Any:
        """The transform for something placed in NDC, or in the axes' units."""
        return self.ndc if ndc else self.ax.transData

    # -- attributes ----------------------------------------------------------

    def line(self, obj: Any) -> dict[str, Any]:
        """``TAttLine`` as matplotlib's colour, width and dashes."""
        width = float(lookup(obj, "fLineWidth", 1))
        return {
            "color": self.colors.rgb(lookup(obj, "fLineColor", 1)),
            "linewidth": styles.points(width),
            "linestyle": styles.dashes(lookup(obj, "fLineStyle", 1), width),
        }

    def fill(self, obj: Any) -> dict[str, Any] | None:
        """``TAttFill`` as a face colour and hatch, or ``None`` for a hollow one."""
        fills, hatch, alpha = styles.fill(lookup(obj, "fFillStyle", 0))
        if not fills:
            return None
        color = self.colors.rgba(lookup(obj, "fFillColor", 0), alpha)
        if hatch is None:
            return {"facecolor": color, "hatch": None, "hatchcolor": None}
        return {"facecolor": "none", "hatch": hatch, "hatchcolor": color}

    def marker(self, obj: Any) -> dict[str, Any]:
        """``TAttMarker`` as matplotlib's marker, size and colours."""
        style = lookup(obj, "fMarkerStyle", 1)
        shape, filled = styles.marker(style)
        color = self.colors.rgb(lookup(obj, "fMarkerColor", 1))
        return {
            "marker": shape,
            "markersize": styles.marker_size(style, lookup(obj, "fMarkerSize", 1)),
            "markerfacecolor": color if filled else "none",
            "markeredgecolor": color,
        }

    def attributes(self, obj: Any, inherited: Any = None, **given: Any) -> dict[str, Any]:
        """``TAttText`` as :func:`~.latex.paint_latex` takes it, with ``given`` over it.

        A member left at zero - as a pave's line or a legend's entry leaves one - takes
        ``inherited``'s, the pave's or legend's, as ROOT's painters do.
        """
        found = {
            "font": int(_attribute(obj, inherited, "fTextFont", 42)),
            "size": float(_attribute(obj, inherited, "fTextSize", TEXT_SIZE)),
            "color": int(_attribute(obj, inherited, "fTextColor", 1)),
            "align": int(_attribute(obj, inherited, "fTextAlign", 11)),
            "angle": float(lookup(obj, "fTextAngle", 0.0) or 0.0),
            "line": int(lookup(obj, "fLineWidth", 2) or 2),
        }
        found.update(given)
        return found


def _attribute(obj: Any, inherited: Any, name: str, default: Any) -> Any:
    """``name`` of ``obj``, or of what it inherits where it is left at zero.

    A zero size, font or alignment is unset and takes ``default``; a zero
    colour that nothing overrides is white, which is what colour 0 is.
    """
    value = lookup(obj, name, None)
    if not value and inherited is not None:
        value = lookup(inherited, name, None)
    if value is None or (not value and name != "fTextColor"):
        return default
    return value
