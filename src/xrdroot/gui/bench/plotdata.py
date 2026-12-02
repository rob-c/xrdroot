"""What the workbench's plot shows, as plain data any face can draw.

The workbench decides *what* is on the plot - the bars of a histogram, a fitted curve, the
shaded window of a side-band study, the drag selection - and a face decides only *how* to paint
it. Keeping that split as frozen dataclasses of NumPy arrays is what lets the Qt window and the
browser draw the same picture, and lets the workbench be tested without either.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

#: How a set of bars is meant to read: the histogram being explored, the same before the
#: selection (drawn behind, lighter), or what a study subtracted.
BarsStyle = Literal["data", "before", "subtracted"]

#: How a shaded band is meant to read: the drag selection, a side-band study's signal window,
#: one of its side bands, or a region - one of the any number of ranges a reader has marked on
#: the plot, which a face draws with its ends written on it and lets the mouse move and remove.
BandStyle = Literal["selection", "window", "sideband", "region"]

#: How a plot asks to be drawn, spelt as ROOT's own draw options so that what the gallery
#: shows is what ``TTree::Draw`` would be told. One expression: HIST (the outline) or E1 (points
#: with error bars). Two: COLZ (heat map), SCAT (the entries as dots), BOX, CONT (contour
#: lines), LEGO2 and SURF1 (turned with the mouse), PROF (the mean of one against the other).
#: Three: P (a scatter in space) or PCOL (the same, coloured by the third).
ChartKind = Literal[
    "HIST", "E1", "COLZ", "SCAT", "BOX", "CONT", "LEGO2", "SURF1", "PROF", "P", "PCOL"
]  # fmt: skip


@dataclass(frozen=True)
class Bars:
    """One binned distribution: ``len(edges) == len(values) + 1``, errors per bin."""

    edges: np.ndarray
    values: np.ndarray
    errors: np.ndarray
    label: str
    style: BarsStyle = "data"


@dataclass(frozen=True)
class Curve:
    """A function drawn over the bars, sampled densely enough to look smooth: a fitted peak,
    or a side-band study's background."""

    x: np.ndarray
    y: np.ndarray
    label: str
    #: The ranges the function was fitted in, when it was fitted in regions: a face draws the
    #: curve solid inside them and dashed across the gaps, where it is a prediction and not a
    #: fit - under a peak, the background its side bands expect. Empty for a fit over the axis.
    ranges: tuple[tuple[float, float], ...] = ()
    #: A function being tried and not yet kept, drawn dashed throughout.
    preview: bool = False
    #: The knots of a fitted spline, their positions and their heights: a face marks them on
    #: the curve as ROOT's ``P`` option marks a ``TSpline``'s, so that a reader sees how many
    #: there are and where the curve was free to bend. ``None`` for a function of a formula.
    knots: tuple[np.ndarray, np.ndarray] | None = None


@dataclass(frozen=True)
class Band:
    """A shaded range of the horizontal axis, ``[low, high)``."""

    low: float
    high: float
    style: BandStyle = "selection"


@dataclass(frozen=True)
class Cells:
    """A two-dimensional histogram as a heat map: ``values[i, j]`` is the cell between
    ``x_edges[i:i + 2]`` and ``y_edges[j:j + 2]``."""

    x_edges: np.ndarray
    y_edges: np.ndarray
    values: np.ndarray


@dataclass(frozen=True)
class Points:
    """A sample of the entries themselves, for a scatter: ``z`` is set when three expressions
    were asked for. ``ranges`` are the axes the sample is drawn in, one ``(low, high)`` per
    coordinate, because a sample's own extremes are not the selection's; ``total`` is how many
    entries the sample stands for, so a face can say "5,000 of 1.2 million shown"."""

    x: np.ndarray
    y: np.ndarray
    z: np.ndarray | None = None
    ranges: tuple[tuple[float, float], ...] = ()
    total: int = 0


@dataclass(frozen=True)
class Profile:
    """``TProfile`` as data: per bin of the horizontal axis, the mean of the vertical expression
    and the error on that mean. A bin too empty to have a mean is left out, so the three arrays
    are as long as each other and may be shorter than the binning."""

    x: np.ndarray
    mean: np.ndarray
    error: np.ndarray
    label: str = ""


@dataclass(frozen=True)
class PlotData:
    """Everything one plot shows, and how it asks to be drawn.

    ``chart`` is ROOT's own draw option (see :data:`ChartKind`), and decides which of the
    fields a face reads: ``bars`` for one expression (HIST, E1); ``cells`` for two drawn binned
    (COLZ, BOX, CONT, LEGO2, SURF1); ``points`` for a scatter of two (SCAT) or three (P, PCOL)
    expressions; ``profile`` for PROF. An empty plot - nothing open yet, or an expression that
    refused - has none of them and says why in ``message``."""

    title: str = ""
    x_label: str = ""
    y_label: str = "entries"
    bars: tuple[Bars, ...] = ()
    curves: tuple[Curve, ...] = ()
    bands: tuple[Band, ...] = ()
    cells: Cells | None = None
    log_y: bool = False
    message: str = ""
    #: The entries the plotted selection kept, for the plot's own corner label.
    entries: int = 0
    #: Labels drawn in the plot's corner, ``(name, value)``: a fit's mean and sigma, a side
    #: band's signal - what a reader wants without opening the study panel.
    notes: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    #: ROOT's draw option for this picture, the one the chart gallery chose.
    chart: ChartKind = "HIST"
    points: Points | None = None
    profile: Profile | None = None
    #: The third axis: what the height of a lego means, or the third expression of a scatter.
    z_label: str = ""
    #: The statistics box, ``(name, value)`` rows as ROOT's own lists them: Entries, Mean,
    #: Std Dev - per axis for more than one expression. ``notes`` follow them in the box.
    stats: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    #: The live cut, for the title's ``{cut}`` as ``TTree::Draw`` writes it; empty without one.
    cut: str = ""

    @property
    def empty(self) -> bool:
        """Nothing to draw: the face shows ``message`` instead."""
        return (not self.bars and self.cells is None and self.points is None
                and self.profile is None)  # fmt: skip
