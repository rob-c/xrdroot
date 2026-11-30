"""Each kind of object this library reads, turned into the layers and frame of its picture.

This is where ROOT's defaults live: a histogram with no option is drawn as
``HIST``, or ``E`` once it keeps the squares of its weights, with its fits
drawn over it; a profile as ``E``; a 2-D histogram as ``COLZ``; a graph as
``ALP``, or what its ``fOption`` was set to; an efficiency as ``AP`` or
``COLZ``; a function as a line through ``fNpx`` points over its range, or
a ``TF2`` as its contour lines. The numbers come from the object; how they
are drawn, from :mod:`~.binned`, :mod:`~.grid` and :mod:`~.scatter`.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from typing import Any

import numpy as np

from ..efficiency import Efficiency
from ..errors import FormatError, UnsupportedFeatureError
from ..formula import FormulaError
from ..function import Function
from ..graph import Graph
from ..graph2d import Graph2D
from ..hist import Histogram
from .attributes import found
from .binned import Binned, binned_layers
from .grid import Grid, grid_layers
from .model import Cloud, Curve, Dots, Frame, Points
from .options import Chosen, choose
from .request import Request, styled
from .scatter import Scatter, scatter_layers

__all__ = [
    "NOT_DRAW",
    "attached",
    "default_graph",
    "graph_titles",
    "titles",
    "efficiency",
    "function",
    "graph",
    "held",
    "histogram",
    "kind_of",
]

#: ``TF1::kNotDraw``: a fit made with option ``0``, kept but not drawn.
NOT_DRAW = 1 << 9

#: The dimensions of a histogram, against the kind of thing its option is read for.
HISTOGRAM_KINDS = {
    1: "histogram",
    2: "two-dimensional histogram",
    3: "three-dimensional histogram",
}


def held(members: Any, key: str) -> Any:
    """Whatever is under ``key`` nearest the top of ``members``: a number, an object, a dict."""
    queue: deque[Any] = deque([members])
    while queue:
        here = queue.popleft()
        if key in here and here[key] is not None:
            return here[key]
        queue.extend(value for value in here.values() if isinstance(value, Mapping))
    return None


#: The members holding each axis of a ``TH1``.
_AXES = ("fXaxis", "fYaxis", "fZaxis")


def _axis_title(members: Any, axis: str) -> str:
    """The title of ``fXaxis``, ``fYaxis`` or ``fZaxis``, which ROOT keeps on every ``TH1``."""
    named = (found(members, axis) or {}).get("TNamed", {})
    return str(named.get("fTitle", ""))


def _timed(members: Any) -> bool:
    """Whether the x axis's labels are times, as ``TAxis::SetTimeDisplay`` sets it."""
    return bool((found(members, "fXaxis") or {}).get("fTimeDisplay", False))


def titles(histogram: Histogram, title: str) -> Frame:
    """The frame of a histogram's picture: its title, the title of each axis, and
    whether x is a time axis.

    The axes it is binned along say theirs; the one its values go up -
    ``fYaxis`` of a 1-D histogram, ``fZaxis`` of a 2-D one - is still kept.
    """
    labels = [axis.title for axis in histogram.axes]
    labels += [_axis_title(histogram.members, axis) for axis in _AXES[len(labels) :]]
    return Frame(title=title, xlabel=labels[0], ylabel=labels[1], zlabel=labels[2],
                 timex=_timed(histogram.members))  # fmt: skip


# -- the functions a histogram or graph carries ------------------------------------------


def _drawable(candidate: Any) -> bool:
    if not isinstance(candidate, Function) or candidate.dimensions != 1:
        return False
    bits = int((found(candidate.members, "TNamed") or {}).get("fBits", 0))
    return not bits & NOT_DRAW


def _sampled(function: Function, request: Request) -> list[Any]:
    """The function as a line through ``fNpx + 1`` points spanning its range."""
    low, high = function.range
    xs = np.linspace(low, high, int(held(function.members, "fNpx") or 100) + 1)
    ys = np.asarray(function(xs), dtype=np.float64)
    look = styled(function.members, request, markers=request.chosen.has("P", "*"))
    if request.chosen.has("P", "*"):
        zeros = np.zeros_like(xs)
        return [Points(xs, ys, zeros, zeros, zeros, zeros, look)]
    return [Curve(xs, ys, look, smooth=request.chosen.has("C"))]


def attached(functions: list[Any], request: Request) -> list[Any]:
    """ROOT's ``FUNC`` layer: every fit hung on the object, unless option ``0`` hid it.

    A function that cannot be worked out here - its formula calls C++ this
    library does not have - is left out, as the thing it was fitted to is
    still worth drawing.
    """
    lines: list[Any] = []
    plain = request.again(Chosen(frozenset()))._replace(marks={}, each=())
    for candidate in functions:
        if not _drawable(candidate):
            continue
        try:
            lines.extend(_sampled(candidate, plain))
        except (FormulaError, UnsupportedFeatureError, FormatError):
            continue
    return lines


# -- histograms and profiles ---------------------------------------------------------------


def _default_flat(histogram: Histogram, chosen: Chosen) -> Chosen:
    """``HIST``, or ``E`` for a profile or a histogram keeping the squares of its weights.

    ``AXIS`` draws the frame's axes and nothing of the histogram, as ``FUNC``
    draws only its functions.
    """
    if chosen.drawing or chosen.has("FUNC") or chosen.has("AXIS"):
        return chosen
    errors = histogram.kind == "MEAN" or histogram.weighted
    return chosen._replace(words=chosen.words | {"E" if errors else "HIST"})


def _normalised(histogram: Histogram, chosen: Chosen) -> float:
    """``NORM``: what to scale by so the bins sum to one - refused for a profile's means."""
    if not chosen.has("NORM"):
        return 1.0
    if histogram.kind == "MEAN":
        raise ValueError(
            f"{histogram.name!r} is a profile, whose bins are means; they do not add up to "
            f"anything that NORM could scale to one"
        )
    total = histogram.sum()
    return 1.0 / total if total else 1.0


def _flat(histogram: Histogram, request: Request) -> tuple[list[Any], Frame]:
    """The histogram as its option says, then its fits - which ``HIST`` itself, and only
    that, leaves out: ROOT's default outline is drawn with them."""
    hidden = request.chosen.has("HIST")
    chosen = _default_flat(histogram, request.chosen)
    request = request._replace(chosen=chosen)
    scale = _normalised(histogram, chosen)
    data = Binned(
        histogram.edges(),
        histogram.values() * scale,
        histogram.errors() * scale,
        styled(histogram.members, request),
    )
    layers = binned_layers(data, request)
    if not hidden:
        layers += attached(histogram.functions, request)
    return layers, titles(histogram, histogram.title)


def _default_grid(chosen: Chosen) -> Chosen:
    """``COLZ``: ROOT's ``COL``, with the scale that says what the colours mean."""
    if chosen.drawing:
        return chosen
    return chosen._replace(words=chosen.words | {"COL", "Z"})


#: ``TH1::kUserContour``: the histogram's levels are the user's, not gStyle's to remake.
USER_CONTOUR = 1 << 10


def _user_contours(members: Any) -> tuple[float, ...]:
    """The levels a user set with ``SetContour(n, levels)``, if one did."""
    levels = held(members, "fContour")
    if not int(held(members, "fBits") or 0) & USER_CONTOUR or levels is None:
        return ()
    return tuple(float(one) for one in levels)


def _counted(request: Request, members: Any) -> Request:
    """The request with as many levels as a ``TF2``'s ``SetContour`` asked for, if it did -
    ``TF2::Paint`` hands its histogram that many, and gStyle's number only with none."""
    levels = held(members, "fContour")
    count = 0 if levels is None else len(levels)
    return request._replace(levels=count) if count else request


def _function_levels(members: Any) -> tuple[float, ...]:
    """A ``TF2``'s levels, when ``SetContour`` was given them; none while they are ``-9999``."""
    levels = held(members, "fContour")
    if levels is None or not len(levels) or float(levels[0]) == -9999:
        return ()
    return tuple(float(one) for one in levels)


def _limits(members: Any) -> tuple[float | None, float | None]:
    """``fMinimum`` and ``fMaximum``, each where it was given - ROOT's ``-1111`` is not."""
    found = [held(members, name) for name in ("fMinimum", "fMaximum")]
    low, high = (None if v is None or float(v) == -1111 else float(v) for v in found)
    return low, high


def _grid(histogram: Histogram, request: Request) -> tuple[list[Any], Frame]:
    if request.chosen.candle:
        from .candleplot import candle_layers

        return candle_layers(histogram, request), titles(histogram, histogram.title)
    chosen = _default_grid(request.chosen)
    scale = _normalised(histogram, chosen)
    grid = Grid(
        histogram.edges(0),
        histogram.edges(1),
        histogram.values() * scale,
        styled(histogram.members, request),
        _user_contours(histogram.members),
        _limits(histogram.members),
    )
    layers = grid_layers(grid, request.again(chosen))
    return layers, titles(histogram, histogram.title)


def _cloud(histogram: Histogram, request: Request) -> tuple[list[Any], Frame]:
    """A 3-D histogram: a marker at each bin with anything in it, or ``ISO`` its surfaces."""
    values = histogram.values() * _normalised(histogram, request.chosen)
    centres = [axis.centers() for axis in histogram.axes]
    xs, ys, zs = np.meshgrid(*centres, indexing="ij")
    iso = request.chosen.has("ISO")
    keep = np.ones(values.shape, dtype=bool) if iso else values != 0
    layer = Cloud(xs[keep], ys[keep], zs[keep], values[keep], request.palette, iso)
    return [layer], titles(histogram, histogram.title)


#: How each number of dimensions is drawn.
_BY_DIMENSION = {1: _flat, 2: _grid, 3: _cloud}


def histogram(obj: Histogram, request: Request) -> tuple[list[Any], Frame]:
    """A histogram or profile of one, two or three dimensions."""
    return _BY_DIMENSION[len(obj.axes)](obj, request)


def graph2d(obj: Graph2D, request: Request) -> tuple[list[Any], Frame]:
    """A ``TGraph2D``: its points in space, sized and coloured by what they hold.

    ``ISO`` asks for the surfaces of equal content instead, which a cloud of markers
    cannot show; the option is read as a graph's, so ``P`` is its default reading.
    """
    x, y, z = obj.x, obj.y, obj.z
    iso = request.chosen.has("ISO")
    layer = Cloud(x, y, z, z, request.palette, iso)
    return [layer], Frame(title=obj.title)


# -- graphs --------------------------------------------------------------------------------


def graph_titles(obj: Any) -> Frame:
    """A graph's axis titles, which ROOT keeps on the histogram it draws the frame with."""
    frame = held(obj.members, "fHistogram")
    if isinstance(frame, Histogram):  # the frame's title where one was set on it, else the graph's
        return titles(frame, frame.title or obj.title)
    return Frame(title=obj.title)


def _graph_scatter(obj: Graph, request: Request) -> Scatter:
    zeros = np.zeros_like(obj.x)
    xerr = obj.xerr or (zeros, zeros)
    return Scatter(obj.x, obj.y, xerr[0], xerr[1], obj.layers, styled(obj.members, request))


def default_graph(obj: Any, chosen: Chosen) -> Chosen:
    """``ALP``, or the ``fOption`` the graph was saved with, as ``TGraph::Draw`` takes it."""
    if chosen.drawing:
        return chosen
    saved = str(held(obj.members, "fOption") or "") or "ALP"
    words = choose(saved, "graph").words
    return chosen._replace(words=chosen.words | words)


def graph(obj: Graph, request: Request) -> tuple[list[Any], Frame]:
    """A graph of any kind: its points, their errors in every layer, and its fits."""
    request = request._replace(chosen=default_graph(obj, request.chosen))
    layers = scatter_layers(_graph_scatter(obj, request), request)
    layers += attached(obj.functions, request)
    return layers, graph_titles(obj)


# -- efficiencies and functions ------------------------------------------------------------


def _efficiency_flat(obj: Efficiency, request: Request) -> tuple[list[Any], Frame]:
    """``TEfficiency::CreateGraph``: the bins anything was tried in, with their intervals."""
    chosen = request.chosen
    if not chosen.drawing:
        chosen = chosen._replace(words=chosen.words | {"A", "P"})
    axis = obj.axes[0]
    tried = obj.total.values() != 0
    low, high = obj.errors()
    half = axis.widths()[tried] / 2
    request = request._replace(chosen=chosen)
    points = Scatter(
        axis.centers()[tried],
        obj.values()[tried],
        half,
        half,
        ((low[tried], high[tried]),),
        styled(obj.members, request),
    )
    frame = titles(obj.total, obj.title)
    return scatter_layers(points, request), frame


def _efficiency_grid(obj: Efficiency, request: Request) -> tuple[list[Any], Frame]:
    """``TEfficiency::CreateHistogram``: the efficiency of each cell, shaded."""
    chosen = _default_grid(request.chosen)
    values = np.where(obj.total.values() != 0, obj.values(), 0.0)
    grid = Grid(obj.total.edges(0), obj.total.edges(1), values, styled(obj.members, request))
    return grid_layers(grid, request.again(chosen)), titles(obj.total, obj.title)


def efficiency(obj: Efficiency, request: Request) -> tuple[list[Any], Frame]:
    """An efficiency of one axis as points with their intervals, of two as a shaded grid."""
    if len(obj.axes) > 2:
        raise UnsupportedFeatureError(
            f"{obj.name!r} is an efficiency of {len(obj.axes)} axes, which has no picture "
            f"here; slice its passed and total histograms down to two and divide those"
        )
    if len(obj.axes) == 1:
        return _efficiency_flat(obj, request)
    return _efficiency_grid(obj, request)


def _function_grid(obj: Function, request: Request) -> tuple[list[Any], Frame]:
    """``TF2::Paint``: the function at the centre of ``fNpx`` by ``fNpy`` cells, as ``cont3``."""
    chosen = request.chosen
    if not chosen.drawing:
        chosen = chosen._replace(words=chosen.words | {"CONTL"})
    (xlow, xhigh), (ylow, yhigh) = obj.range
    xedges = np.linspace(xlow, xhigh, int(held(obj.members, "fNpx") or 30) + 1)
    yedges = np.linspace(ylow, yhigh, int(held(obj.members, "fNpy") or 30) + 1)
    xs, ys = np.meshgrid((xedges[1:] + xedges[:-1]) / 2, (yedges[1:] + yedges[:-1]) / 2)
    values = np.asarray(obj(xs.T.ravel(), ys.T.ravel()), dtype=np.float64)
    values = values.reshape(len(xedges) - 1, len(yedges) - 1)
    grid = Grid(xedges, yedges, values, styled(obj.members, request), _function_levels(obj.members))
    return grid_layers(grid, _counted(request, obj.members).again(chosen)), Frame(title=obj.title)


def function(obj: Function, request: Request) -> tuple[list[Any], Frame]:
    """A ``TF1`` as its curve, a ``TF2`` as its contours; a ``TF3`` has no picture here."""
    if obj.dimensions == 2:
        return _function_grid(obj, request)
    if obj.dimensions != 1:
        raise UnsupportedFeatureError(
            f"{obj.name!r} is a function of {obj.dimensions} variables, which has no picture "
            f"here; evaluate it on a grid and slice that down to two"
        )
    return _sampled(obj, request), Frame(title=obj.title)


def kind_of(obj: Any) -> str:
    """The kind of thing a histogram's, efficiency's or function's option is read as.

    That depends on its dimensions: an efficiency of one axis is drawn as a
    graph is, and a ``TF2`` as a 2-D histogram.
    """
    if isinstance(obj, Histogram):
        return HISTOGRAM_KINDS[len(obj.axes)]
    if isinstance(obj, Efficiency):
        return {1: "graph", 2: HISTOGRAM_KINDS[2]}.get(len(obj.axes), HISTOGRAM_KINDS[3])
    return HISTOGRAM_KINDS[2] if obj.dimensions == 2 else "function"


# -- scatter plots -----------------------------------------------------------------------------


def _shaded(fractions: Any, palette: Any) -> tuple[str, ...]:
    """Each point's colour from the palette, by its fraction along it."""
    from .colors import PALETTES
    from .colors import palette as named

    if callable(palette):  # a colour map, as a canvas hands its saved palette over
        return tuple(_hex(palette(float(t))) for t in fractions)
    shades = named(palette) or PALETTES["bird"]
    return tuple(shades[round(float(t) * (len(shades) - 1))] for t in fractions)


def _hex(rgba: Any) -> str:
    """A colour map's ``(r, g, b, a)`` as ``#rrggbb``."""
    return "#" + "".join(f"{round(float(channel) * 255):02x}" for channel in rgba[:3])


def scatterplot(obj: Any, request: Request) -> tuple[list[Any], Frame]:
    """A ``TScatter``: each point's marker in its colour and size; in space, a cloud."""
    look = styled(obj.members, request, markers=True)
    fractions = obj.colour_fractions()
    frame = titles(obj.frame(), obj.frame().title or obj.title)
    if obj.z is not None:
        values = fractions if fractions is not None else np.zeros(len(obj))
        return [Cloud(obj.x, obj.y, obj.z, values, request.palette)], frame
    if fractions is None:  # no colour values: every marker the marker's own colour
        colours, scale = (look.marker_color or "#000000",) * len(obj), None
    else:
        colours, scale = _shaded(fractions, request.palette), obj.colour_scale()
    layer = Dots(obj.x, obj.y, colours, obj.marker_sizes(), look, scale, request.palette)
    return [layer], frame
