"""What the plot shows, worked out from the engine's own answers.

The workbench decides *what* is drawn; this turns what the engine booked into the frozen
arrays a face paints: the bars of a distribution, the same distribution before the selection
behind them, a fitted curve sampled across its range, the shaded window and side bands of a
side-band study, and the cells of a two-dimensional expression. Nothing here knows what a
widget is, and nothing here decides anything - the numbers are the engine's.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...treeview import Comparison
from ..workbench import numeric
from .charts import PROFILE_MINIMUM
from .plotdata import Band, Bars, BarsStyle, Cells, Curve, PlotData, Profile, Pulls

#: How many points a fitted curve is sampled at across its range: enough that a peak a hundred
#: bins wide still looks like a curve, few enough that a drag can be answered as it happens.
SAMPLES = 400


def counted(viewer: Any, cut: str | None = None) -> tuple[int, int]:
    """How many entries a selection keeps, and how many the tree holds.

    Counted by the engine's own draw of one column rather than by reading the tree, so the
    number in the status bar is the number of fills the picture behind it is made of.
    """
    drawn = viewer.plot(_counting_column(viewer), cut=cut, record=False)
    return int(drawn.selected), int(viewer.entries)


def _counting_column(viewer: Any) -> str:
    """The column a cut is counted on: the first one a histogram can be filled with."""
    columns = numeric(viewer)
    if not columns:
        raise UnsupportedFeatureError(
            "a cut is counted on a column of one number per entry, and this tree holds none: "
            "every branch is an array or a string, so there is nothing to fill a histogram with"
        )
    return columns[0]


def bars_of(histogram: Any, style: BarsStyle = "data", label: str = "") -> Bars:
    """One booked distribution as a face draws it: its edges, what is in each bin, its errors."""
    return Bars(
        edges=np.asarray(histogram.edges(), dtype=float),
        values=np.asarray(histogram.values(), dtype=float),
        errors=np.asarray(histogram.errors(), dtype=float),
        label=label or str(histogram.name),
        style=style,
    )


def before_of(viewer: Any, expression: str, drawn: Any) -> Bars:
    """The same distribution with no cut at all, on the binning the plot was booked with.

    A newcomer's first surprise is that a cut *removed* something, and a number in a cut row
    does not show what went: the shape behind the bars does.
    """
    axis = drawn.axes[0]
    before = viewer.plot(
        expression, cut="", bins=(int(axis.nbins), float(axis.low), float(axis.high)),
        record=False,
    )
    return bars_of(before, "before", f"{expression} before the cut")


def cells_of(histogram: Any) -> Cells:
    """A two-dimensional draw as a heat map: one binning per axis, and the counts between them."""
    return Cells(
        x_edges=np.asarray(histogram.edges(0), dtype=float),
        y_edges=np.asarray(histogram.edges(1), dtype=float),
        values=np.asarray(histogram.values(), dtype=float),
    )


def profile_of(drawn: Any, label: str) -> Profile:
    """A two-expression draw as ``TProfile`` gives it: the mean of the vertical expression in
    each bin of the horizontal one, with the error on that mean.

    A bin holding fewer than :data:`~.charts.PROFILE_MINIMUM` entries is left out, because the
    mean of one entry is that entry and the line through such means is a line through noise;
    leaving the bins out rather than drawing them empty is what keeps the means that are worth
    reading joined to each other and not to a hole.
    """
    edges = np.asarray(drawn.edges(), dtype=float)
    centres = (edges[:-1] + edges[1:]) / 2
    means = np.asarray(drawn.values(), dtype=float)
    errors = np.asarray(drawn.errors(), dtype=float)
    entries = np.asarray(drawn.bin_entries(), dtype=float)
    keep = entries >= PROFILE_MINIMUM
    return Profile(x=centres[keep], mean=means[keep], error=errors[keep], label=label)


def curve_of(function: Any, ends: tuple[float, float], label: str,
             ranges: tuple[tuple[float, float], ...] = (),
             preview: bool = False) -> Curve:  # fmt: skip
    """A fitted function sampled across the range it was fitted over, at :data:`SAMPLES` points.

    ``ranges`` says where the fit was made when it was made in regions: a face draws the curve
    solid inside them and dashed across the gaps, where it is a prediction and not a fit - under
    a peak, the background its side bands expect. ``preview`` marks a function being tried, which
    is dashed throughout because nothing has been kept.
    """
    points = np.linspace(float(ends[0]), float(ends[1]), SAMPLES)
    return Curve(x=points, y=np.asarray(function(points), dtype=float), label=label,
                 ranges=ranges, preview=preview)


def graph_curve(graph: Any, label: str) -> Curve:
    """A stored graph as a line: its points, in the order the file wrote them."""
    return Curve(x=np.asarray(graph.x, dtype=float), y=np.asarray(graph.y, dtype=float),
                 label=label)


def side_bands(window: tuple[float, float], span: tuple[float, float],
               sidebands: tuple[tuple[float, float], ...] | None) -> tuple[Band, ...]:
    """The shaded side bands: the ones a study named, or everything in the span outside the
    window, which is what a study that names none fits its background to."""
    regions = ((span[0], window[0]), (window[1], span[1])) if sidebands is None else sidebands
    bands = [Band(min(first, second), max(first, second), "sideband")
             for first, second in regions]
    return tuple(one for one in bands if one.low < one.high)


def pulls_of(centres: np.ndarray[Any, Any], values: np.ndarray[Any, Any],
             function: Any, fitted: np.ndarray[Any, Any]) -> Pulls:  # fmt: skip
    """What a kept fit leaves over, bin by bin: ``(data - fit) / error``.

    The error is the bin's own Poisson one, with an empty bin given one rather than nought - the
    strip a ROOT user draws by hand under a fitted pad, and the fastest way to see that the
    model is wrong in a way a chi-square per degree of freedom hides: it is right on average and
    wrong in shape here, or wrong at one end there.
    """
    errors = np.sqrt(np.where(values > 0, values, 1.0))
    return Pulls(x=np.asarray(centres, dtype=float),
                 value=(np.asarray(values, dtype=float) - np.asarray(function(
                     np.asarray(centres, dtype=float)), dtype=float)) / errors,
                 fitted=np.asarray(fitted, dtype=bool))


def comparison_plot(name: str, found: Comparison, log_y: bool = False) -> PlotData:
    """One branch before and after the cut on one binning, with the distance in its title.

    The distance is what says which column the selection sculpted, so it belongs in the title
    of the tile rather than in a table beside it: the order is the answer, and the number says
    how much of one.
    """
    return PlotData(
        title=f"{name} · d={found.distance:.3g}",
        x_label=name,
        bars=(bars_of(found.before, "before", "before"),
              bars_of(found.after, "data", "after the cut")),
        log_y=log_y,
    )
