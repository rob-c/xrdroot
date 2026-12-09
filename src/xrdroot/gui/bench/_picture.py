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
from ...graph2d import Graph2D
from ...stacks import MultiGraph, Stack
from ...treeview import Comparison
from ..workbench import numeric
from .charts import PROFILE_MINIMUM
from .plotdata import Band, Bars, BarsStyle, Cells, Curve, PlotData, Points, Profile, Pulls

#: How many points a fitted curve is sampled at across its range: enough that a peak a hundred
#: bins wide still looks like a curve, few enough that a drag can be answered as it happens.
SAMPLES = 400
#: Maximum non-empty voxels shown for a stored 3-D histogram so turning stays responsive.
VOXEL_LIMIT = 5_000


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


def _axis_bars(bars: Any, count: int) -> tuple[np.ndarray, np.ndarray]:
    """One axis's error bars as ``(low, high)`` float arrays, or zeros when absent."""
    if bars is None:
        zeros = np.zeros(count, dtype=float)
        return (zeros, zeros)
    return (np.asarray(bars[0], dtype=float), np.asarray(bars[1], dtype=float))


def _graph_errors(
    graph: Any,
) -> tuple[tuple[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]] | None:
    """Per-point error bars ``((x_low, x_high), (y_low, y_high))``, or ``None`` when absent."""
    xerr = getattr(graph, "xerr", None)
    yerr = getattr(graph, "yerr", None)
    if xerr is None and yerr is None:
        return None
    count = len(graph.x)
    return (_axis_bars(xerr, count), _axis_bars(yerr, count))


def graph_curve(graph: Any, label: str) -> Curve:
    """A stored graph as marked points with optional error bars, in the order the file wrote."""
    return Curve(
        x=np.asarray(graph.x, dtype=float),
        y=np.asarray(graph.y, dtype=float),
        label=label,
        errors=_graph_errors(graph),
        markers=True,
    )


def _title_parts(title: str) -> tuple[str, str, str, str]:
    """Split a ROOT ``title;x;y;z`` string into four trimmed labels."""
    parts = [part.strip() for part in str(title).split(";")]
    while len(parts) < 4:
        parts.append("")
    return parts[0], parts[1], parts[2], parts[3]


def _padded_axis(span: tuple[float, float]) -> tuple[float, float]:
    """Ensure a 3-D axis has non-zero width when points collapse to a single value."""
    low, high = span
    return (low - 1.0, high + 1.0) if abs(high - low) < 1e-9 else (low, high)


def _axis_label(preferred: str, fallback: str) -> str:
    """Return ``preferred`` when non-empty, else ``fallback``."""
    return preferred if preferred else fallback


def _graph2d_surface(held: Graph2D, item: Any, labels: tuple[str, str, str]) -> PlotData:
    """A stored ``TGraph2D`` of 3+ points rendered as a rotatable 3-D ``SURF1`` surface."""
    hist = held.histogram()
    x_lab, y_lab, z_lab = labels
    return PlotData(
        title=item.detail,
        x_label=_axis_label(x_lab, _axis_label(hist.axes[0].label, "x")),
        y_label=_axis_label(y_lab, _axis_label(hist.axes[1].label, "y")),
        z_label=_axis_label(z_lab, "z"),
        cells=cells_of(hist),
        chart="SURF1",
        entries=len(held),
    )


def _graph2d_cloud(held: Graph2D, item: Any, labels: tuple[str, str, str]) -> PlotData:
    """A stored ``TGraph2D`` with fewer than 3 points rendered as a 3-D point cloud."""
    x_lab, y_lab, z_lab = labels
    ranges = tuple(_padded_axis(held.extent(axis)) for axis in (0, 1, 2))
    return PlotData(
        title=item.detail,
        x_label=_axis_label(x_lab, "x"),
        y_label=_axis_label(y_lab, "y"),
        z_label=_axis_label(z_lab, "z"),
        points=Points(x=held.x, y=held.y, z=held.z, ranges=ranges, total=len(held)),
        chart="PCOL",
        entries=len(held),
    )


def _graph2d_plot(held: Graph2D, item: Any) -> PlotData:
    """A stored ``TGraph2D``: Delaunay surface (``SURF1``) for 3+ points, else 3-D points."""
    _head, x_lab, y_lab, z_lab = _title_parts(held.title)
    labels = (x_lab, y_lab, z_lab)
    if len(held) >= 3:
        return _graph2d_surface(held, item, labels)
    return _graph2d_cloud(held, item, labels)


def _multi_graph_plot(held: MultiGraph, item: Any, log_y: bool) -> PlotData:
    """A stored ``TMultiGraph``: all non-empty graphs overlaid in one frame."""
    _head, x_lab, y_lab, _z = _title_parts(held.title)
    curves = tuple(graph_curve(one, one.name) for one in held if len(one))
    return PlotData(
        title=item.name,
        x_label=_axis_label(x_lab, item.name),
        y_label=_axis_label(y_lab, "y"),
        curves=curves,
        log_y=log_y,
        entries=sum(len(one) for one in held),
        message="" if curves else f"{item.name} holds no points to draw",
    )


def _graph_plot(held: Any, item: Any, log_y: bool) -> PlotData:
    """A stored 1-D graph, multi-graph, or 2-D graph as a :class:`PlotData`."""
    if isinstance(held, Graph2D):
        return _graph2d_plot(held, item)
    if isinstance(held, MultiGraph):
        return _multi_graph_plot(held, item, log_y)
    _head, x_lab, y_lab, _z = _title_parts(held.title)
    return PlotData(
        title=item.name,
        x_label=_axis_label(x_lab, item.name),
        y_label=_axis_label(y_lab, "y"),
        curves=(graph_curve(held, item.name),),
        log_y=log_y,
        entries=len(held),
    )


def _th3_plot(held: Any, item: Any) -> PlotData:
    """A stored 3-D histogram as a rotatable 3-D cloud of its non-empty voxel centres."""
    values = np.asarray(held.values(), dtype=float)
    nonempty = np.argwhere(np.isfinite(values) & (values != 0.0))
    if len(nonempty) > VOXEL_LIMIT:
        weights = np.abs(values[nonempty[:, 0], nonempty[:, 1], nonempty[:, 2]])
        nonempty = nonempty[np.argpartition(weights, -VOXEL_LIMIT)[-VOXEL_LIMIT:]]
    centres = [0.5 * (np.asarray(held.edges(i), dtype=float)[:-1]
                      + np.asarray(held.edges(i), dtype=float)[1:]) for i in range(3)]
    ranges = tuple((float(axis.low), float(axis.high)) for axis in held.axes)
    return PlotData(
        title=item.detail,
        x_label=held.axes[0].label or "x",
        y_label=held.axes[1].label or "y",
        z_label=held.axes[2].label or "z",
        points=Points(
            x=centres[0][nonempty[:, 0]],
            y=centres[1][nonempty[:, 1]],
            z=centres[2][nonempty[:, 2]],
            ranges=ranges,
            total=int(held.entries),
        ),
        chart="PCOL",
        entries=int(held.entries),
    )


def _stack_plot(held: Stack, item: Any, log_y: bool) -> PlotData:
    """A stored ``THStack``: its 1-D histograms overlaid on one frame."""
    hists = [one for one in held if len(one.axes) == 1]
    if not hists:
        return PlotData(title=item.detail, message=f"{item.name} holds no 1-D histograms to draw")
    bars = tuple(bars_of(one, "data" if idx == 0 else "subtracted", one.name)
                 for idx, one in enumerate(hists))
    return PlotData(
        title=item.detail,
        x_label=hists[0].axes[0].label,
        bars=bars,
        log_y=log_y,
        entries=sum(int(one.entries) for one in hists),
    )


def stored_plot(held: Any, item: Any, log_y: bool = False) -> PlotData:
    """Show any stored 1-D/2-D/3-D histogram, stack, or graph from a ROOT file."""
    if item.kind == "graph":
        return _graph_plot(held, item, log_y)
    if isinstance(held, Stack):
        return _stack_plot(held, item, log_y)
    dim = len(held.axes)
    if dim == 2:
        return PlotData(
            title=item.detail,
            x_label=held.axes[0].label or "x",
            y_label=held.axes[1].label or "y",
            cells=cells_of(held),
            chart="COLZ",
            entries=int(held.entries),
        )
    if dim == 3:
        return _th3_plot(held, item)
    return PlotData(
        title=item.detail,
        x_label=held.axes[0].label,
        bars=(bars_of(held, "data", item.name),),
        log_y=log_y,
        entries=int(held.entries),
    )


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
