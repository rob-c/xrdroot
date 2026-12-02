"""The ways of drawing a set of expressions, as ROOT's own draw options.

The number of expressions decides what can be offered: one expression is a distribution, two
are a picture of one against the other, three are a cloud in space - and each of those has its
few ways of being drawn, which ROOT has named for thirty years. Keeping that table here, as
data, is what lets the gallery offer what ``TTree::Draw`` would accept, and lets the workbench
be asked for a chart by the same word the macro prints: a card the reader clicks is
``LEGO2``, and ``LEGO2`` is what the step list and the exported macro both say.

Nothing here knows what a widget is, and nothing here reads a file.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...errors import UnsupportedFeatureError
from .plotdata import ChartKind

__all__ = [
    "BINS",
    "CHARTS",
    "PROFILE_MINIMUM",
    "SAMPLE",
    "Chart",
    "bins_of",
    "charts_for",
    "default_chart",
]


@dataclass(frozen=True)
class Chart:
    """One way of drawing: ROOT's draw option, the plain words a reader is offered beside it,
    and how many expressions it draws."""

    #: ROOT's own draw option - what ``TTree::Draw`` is told, and what a face names the card.
    option: ChartKind
    #: The plain name the gallery shows above the option: "Show, then name".
    name: str
    #: How many expressions this chart draws: one, two or three, and nothing else.
    expressions: int


#: Every way of drawing, in the gallery's order and grouped by how many expressions it draws:
#: the first of each group is that group's default, which is the chart a plot starts as.
#: The canvas section of the design note names what each one is painted from.
CHARTS: tuple[Chart, ...] = (
    Chart("HIST", "Histogram", 1),
    Chart("E1", "Points", 1),
    Chart("COLZ", "Heat map", 2),
    Chart("SCAT", "Scatter", 2),
    Chart("BOX", "Boxes", 2),
    Chart("CONT", "Contours", 2),
    Chart("LEGO2", "Lego", 2),
    Chart("SURF1", "Surface", 2),
    Chart("PROF", "Profile", 2),
    Chart("P", "3-D scatter", 3),
    Chart("PCOL", "3-D colour", 3),
)

#: How many bins each binned chart uses across and up, unless the caller gives a count: a heat
#: map is read cell by cell and takes the finest grid, a box needs room to show an area and
#: takes the coarsest, and a profile is binned as finely as the means it holds can bear.
BINS: dict[str, int] = {
    "COLZ": 44, "BOX": 22, "CONT": 40, "LEGO2": 30, "SURF1": 34, "PROF": 40,
}  # fmt: skip

#: The bins a binned chart is booked with when the table names no count for it.
ROOT_BINS = 40

#: How many entries a scatter draws at most: a scatter is read as a density, so a few thousand
#: discs make the same shape as a million and paint in a fraction of the time. The 3-D charts
#: draw fewer, because a disc in space is larger and more opaque than one on a plane.
SAMPLE: dict[str, int] = {"SCAT": 9_000, "P": 5_000, "PCOL": 5_000}

#: How many entries a profile bin needs before its mean is drawn: a mean of one or two entries
#: is a line between two noisy points, which reads as a measurement of something.
PROFILE_MINIMUM = 3


def charts_for(count: Any) -> tuple[Chart, ...]:
    """The ways of drawing ``count`` expressions, in the gallery's order, the default first.

    A count ROOT has no draw for - nought expressions, or four - offers nothing at all rather
    than a card that would draw something else: the gallery of a picture that cannot be drawn
    is empty, and the workbench refuses the expression long before a reader clicks.
    """
    return tuple(one for one in CHARTS if one.expressions == count)


def default_chart(count: Any) -> str:
    """The chart a plot of ``count`` expressions starts as: the first card of its group.

    A plot whose expression count changes falls back to this, because a lego of two
    expressions says nothing about how to draw one, which has no lego at all.
    """
    offered = charts_for(count)
    if not offered:
        raise UnsupportedFeatureError(
            f"a picture is of one, two or three expressions and {count!r} is not a number of "
            "them · draw one expression for a distribution, two for a heat map of one against "
            "the other, or three for a cloud in space"
        )
    return offered[0].option


def bins_of(chart: str) -> int:
    """How many bins across and up ``chart`` is binned with: the chart's own count from the
    table above, and a plain 40 for anything the table does not name."""
    return BINS.get(str(chart), ROOT_BINS)
