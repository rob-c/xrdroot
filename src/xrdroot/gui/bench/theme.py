"""The workbench's one theme: paper, and ROOT's colours for what is drawn on it.

There is one theme, so there is no theme machinery: the note's table of tokens, typed once
here, read by the painter and - in the shell - by the window's style sheet, so that a coloured
input and a coloured bar cannot drift apart. kBird sits beside it because everything coloured
by a *value* is coloured by it - a heat map's cells, a lego's columns, a contour line - and it
is ROOT's own palette rather than one invented here, which is what makes a picture drawn here
look like the same picture drawn by ROOT.

No Qt: a headless process that wants the numbers behind a colour must not need a toolkit, and
:func:`kbird` returning three integers lets the painter, a test and a future backend agree.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

__all__ = ["BIRD", "PAPER", "kbird"]

#: ROOT's nine published kBird stops - colour 57, its default palette since 6.0 - as red, green
#: and blue in 0..1: dark violet, blue, teal, green, yellow. An empty bin is not drawn at all,
#: so the darkest end is only ever as dark as the smallest content there is.
BIRD: Final[tuple[tuple[float, float, float], ...]] = (
    (0.2082, 0.1664, 0.5293),
    (0.0592, 0.3599, 0.8684),
    (0.0780, 0.5041, 0.8385),
    (0.0232, 0.6419, 0.7914),
    (0.1802, 0.7178, 0.6425),
    (0.5301, 0.7492, 0.4662),
    (0.8186, 0.7328, 0.3499),
    (0.9956, 0.7862, 0.1968),
    (0.9764, 0.9832, 0.0539),
)

#: The theme, by the note's own token names. Frozen because a colour that a painter can change
#: is a colour that a bug can change: the table is the design, and it is read, never written.
PAPER: Final[Mapping[str, str]] = MappingProxyType({
    "bg": "#E6E7EA",  #: the window behind the pad
    "panel": "#F4F4F5",  #: header, side columns, footer
    "card": "#FFFFFF",  #: inputs, buttons, cut and result cards
    "canvas": "#FFFFFF",  #: the pad itself - paper, whatever the system's theme
    "ink": "#000000",  #: the frame, the ticks, their labels, titles, the statistics box
    "line": "#C6C9CF",  #: the window's borders and dividers, and the pad's own grey edge
    "text": "#14161A",  #: the window's text
    "mute": "#565C67",  #: hints and the words of an empty plot
    "faint": "#8C929C",  #: the grid's dots and the pad's line of instruction
    "accent": "#1F4FA3",  #: the chosen thing, links, the one filled button
    "data": "#1A2F8F",  #: a histogram's outline, a scatter's dots
    "fill": "#7D99D1",  #: a histogram's fill at 47% - ROOT's colour 38
    "fit": "#E3120B",  #: fitted curves and their rows in the statistics box (ROOT's kRed)
    "region": "#B86E00",  #: a dragged region: its edges, its label's border, its fill at 12%
    "good": "#1B8A4B",  #: a cut that parses
})  # fmt: skip

#: How many gaps there are between the stops: what a portion of the scale is multiplied by.
_GAPS = len(BIRD) - 1


def kbird(portion: float) -> tuple[int, int, int]:
    """ROOT's kBird at ``portion`` of the way up its scale, as ``(red, green, blue)`` in 0..255.

    Linear between the nine published stops, because that is what ``TColor::CreateGradient``
    does: drawing a heat map from the same interpolation as ROOT is what makes the two pictures
    recognisably the same one. A portion outside the scale is clamped rather than wrapped, so a
    bin over the top of the axis is drawn in the top colour instead of in the bottom one.
    """
    place = min(max(float(portion), 0.0), 1.0) * _GAPS
    stop = min(int(place), _GAPS - 1)
    low, high = BIRD[stop], BIRD[stop + 1]
    mix = place - stop
    return (
        round((low[0] + (high[0] - low[0]) * mix) * 255),
        round((low[1] + (high[1] - low[1]) * mix) * 255),
        round((low[2] + (high[2] - low[2]) * mix) * 255),
    )
