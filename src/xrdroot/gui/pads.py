"""A pad whose data turns over: the page plotly draws for the options a raster cannot show.

A ``LEGO``, ``SURF`` or ``ISO`` option asks for a surface; the flat raster of a pad
cannot show one, and the canvas says so and skips it. Here the same pad's data becomes
a plotly page instead, which is the drawing the option asked for: it turns, zooms and
hovers with no GL context of our own. The pad is read through its own objects - the
``primitives`` it holds and each one's ``_xrd`` engine - so this leaf never imports
the layer that built them.
"""

from __future__ import annotations

from typing import Any

from ..errors import UnsupportedFeatureError

__all__ = ["deep", "page"]


def _drawn(canvas: Any) -> list[tuple[Any, str]]:
    """The pad's primitives and their options, straight from the object a widget embedded."""
    held = getattr(canvas, "primitives", None) or []
    return [(obj, str(option)) for obj, option in held]


def deep(canvas: Any) -> bool:
    """Whether the pad was drawn with an option that needs three dimensions - LEGO, SURF, ISO.

    The canvas skips exactly these on its flat axes, so whoever embeds a pad asks this
    before showing its raster: what the pad asked for is a surface, and the page turns.
    """
    return any(
        any(word in option.upper() for word in ("LEGO", "SURF", "ISO"))
        for _, option in _drawn(canvas)
    )


def page(canvas: Any, full_html: bool = True) -> str:
    """The pad's data as plotly's HTML - the surface the deep option asked for, turning.

    Each primitive's engine object is pictured - the same :func:`xrdroot.plot.picture`
    every backend draws - and the pictures land on one plotly figure. What comes back
    carries plotly with it, so it needs no network and no files beside it: a whole
    document by default, or the one div that holds the figure when a page embeds it
    among its own panels. A pad with no data is refused in a sentence, because an
    empty page would say the pad drew something.
    """
    from plotly.io import to_html

    from ..plot import api as drawing
    from ..plot import picture as of

    figure = None
    for obj, option in _drawn(canvas):
        engine = getattr(obj, "_xrd", None)
        if engine is None:
            continue  # chrome - a text, a pave - is not data and has no surface to turn
        figure = drawing.draw_picture(of(engine, option), figure, "plotly")
    if figure is None:
        raise UnsupportedFeatureError(
            f"{getattr(canvas, 'GetName', lambda: canvas)()} holds no data to turn over; "
            "draw a histogram, a graph or a function on it first"
        )
    return str(to_html(figure, include_plotlyjs=True, full_html=full_html))
