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
#: selection (drawn behind, lighter), what a study subtracted, or the entries inside the regions
#: marked on another expression, drawn over everything shown in the regions' own colour.
BarsStyle = Literal["data", "before", "subtracted", "regions"]

#: How a shaded band is meant to read: the drag selection, a side-band study's signal window,
#: one of its side bands, or a region - one of the any number of ranges a reader has marked on
#: the plot, which a face draws with its ends written on it and lets the mouse move and remove.
BandStyle = Literal["selection", "window", "sideband", "region"]

#: The outline of a region marked on a picture of two expressions. Each is a cut a reader can
#: read: a rectangle and an ellipse are plain formulas, a polygon is a ``TCutG``.
ShapeKind = Literal["rectangle", "ellipse", "polygon"]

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
    #: Optional per-point error bars for a stored graph: ``((x_low, x_high), (y_low, y_high))``.
    errors: tuple[tuple[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]] | None = None
    #: Whether to draw data markers at each point (stored graphs), rather than a fit curve alone.
    markers: bool = False


@dataclass(frozen=True)
class Band:
    """A shaded range of the horizontal axis, ``[low, high)``."""

    low: float
    high: float
    style: BandStyle = "selection"
    #: A region's name, written with its ends above the frame: ``band 1``, ``peak``.
    label: str = ""
    #: The axis the range is of. A band of the vertical axis is a horizontal stripe: a region
    #: marked on an expression that is now drawn up the page.
    axis: Literal["x", "y"] = "x"


@dataclass(frozen=True)
class Shape:
    """A region marked on a picture of two expressions.

    ``x`` and ``y`` are its corners: two opposite ones for a rectangle, the same two for the
    ellipse drawn inside that rectangle, and every corner in order for a polygon, which a face
    closes itself. Any number may be on a plot, and they are regions like the bands of one
    axis - labelled, moved and removed with the mouse."""

    kind: ShapeKind
    x: np.ndarray
    y: np.ndarray
    label: str = ""


@dataclass(frozen=True)
class Surface:
    """A function of two variables fitted to the cells, sampled on a grid: ``z[i, j]`` is its
    height at ``x[i]``, ``y[j]``.

    ``levels`` are the heights a face draws its contours at over a flat picture - for a peak,
    those holding one, two and three sigma of it; on a lego or a surface the same grid is drawn
    as a wire mesh. A ``preview`` is a function being tried, drawn dashed."""

    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    levels: tuple[float, ...] = ()
    label: str = ""
    preview: bool = False


@dataclass(frozen=True)
class Pulls:
    """What a kept fit leaves over, per bin: (data - fit) / error, for the strip under the pad.

    ``fitted`` says which bins the fit was made to; a face draws the others hollow, because
    between two side bands the pull of a bin measures the signal and not the fit."""

    x: np.ndarray
    value: np.ndarray
    fitted: np.ndarray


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
    #: The regions marked on a picture of two expressions.
    shapes: tuple[Shape, ...] = ()
    #: A fitted function of two variables, drawn as contours or as a mesh.
    surface: Surface | None = None
    #: The pulls of the kept fit, for the strip under the pad; ``None`` without a kept fit.
    pulls: Pulls | None = None
    #: The projections drawn in the margins of a flat picture that has regions: the bars above
    #: the frame, then those to its right, each the whole (``data``) and the part inside the
    #: regions (``regions``). ``None`` when there is nothing to project.
    margins: tuple[tuple[Bars, ...], tuple[Bars, ...]] | None = None
    #: The kept two-variable fit's own projections over those strips, one `Curve` an axis in the
    #: strips' order - x first - drawn in red over the bars of the same strip. A fit that is wrong
    #: in shape shows here before anywhere else: a ridge it misses is a red line beside the bars
    #: it should lie on. Empty without a kept fit, and on one axis, whose margins have none.
    margin_fits: tuple[Curve, ...] = ()

    @property
    def empty(self) -> bool:
        """Nothing to draw: the face shows ``message`` instead."""
        return (not self.bars and not self.curves and self.cells is None
                and self.points is None and self.profile is None)  # fmt: skip
