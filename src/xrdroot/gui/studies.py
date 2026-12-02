"""The workbench's study and comparison panels: the picture each draws and the table beside it.

A panel is still a page's answer with no Dash in it: it takes the viewer and the boxes the
user filled, presses the engine's own verb, and hands back the figure as plotly's JSON and
the answer as an HTML table. A plot dragged while looking is a preview and records nothing;
the buttons — Plot, Fit peak, Side band, Subtract, Save pass — are pressed on purpose and do
record a step, so the macro the session exports replays exactly what was pressed and nothing
that was merely looked at.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..plot import plot
from ..treeview import Comparison, TTreeViewer
from ..viewsession import Region
from .workbench import REFUSED, attempt, region, table_html

__all__ = [
    "FIT_OPTION",
    "MAX_COLUMNS",
    "MAX_PANELS",
    "compare_figure",
    "compared",
    "n_minus_one_figure",
    "named_bands",
    "peak_panel",
    "plot_figure",
    "sideband_panel",
    "studied",
    "subtract_panel",
]

#: How many columns of small multiples a comparison draws: past a dozen the panels are
#: thumbnails, and what says which branch moved is their order, not their shapes.
MAX_COLUMNS = 12

#: How many columns a comparison draws at all, most sculpted first: two full rows of tiles
#: is already more than a reader takes in at once.
MAX_PANELS = 2 * MAX_COLUMNS

#: The option a peak is fitted with from the page: the engine's own default, and ``Q``
#: because this face fits on every press of the button and Minuit's banner belongs in a log
#: where someone asked for it. The engine's default stays as it is — a script that wants the
#: banner prints it.
FIT_OPTION = "L R Q"


def plot_figure(
    viewer: TTreeViewer,
    expression: str,
    bins: Any = None,
    low: Any = None,
    high: Any = None,
    record: bool = False,
    cut: str | None = None,
) -> dict[str, Any]:
    """The plot pane: the expression drawn as the engine books it, with a horizontal
    box-select armed — every study here reads a range of x, so a drag that covered two axes
    would offer a y range nothing on the page asks for.

    ``record`` is the Plot button: pressed, the gesture becomes a step the exported macro
    replays. Typing in the boxes draws the same picture and records nothing, because a step
    that has to be replayed would then be a keystroke rather than a result.

    ``cut`` is the selection the picture answers to — the page's own store of the viewer's
    live cut, so that what is drawn and what the cut list says can be seen to be one thing.
    """
    if not str(expression).strip():
        return {}
    drawn = viewer.plot(
        str(expression), cut=cut, bins=_bins(bins), low=_number(low), high=_number(high),
        record=record,
    )
    return _selectable(_pictured([drawn]))


def peak_panel(
    viewer: TTreeViewer,
    expression: str,
    model: str = "gaus",
    window: Any = None,
    bins: Any = None,
    low: Any = None,
    high: Any = None,
) -> tuple[dict[str, Any], str]:
    """The peak study the button asks for: the histogram with the fitted curve over it as a
    line, the range the fit looked at shaded beneath, and the fit's answer beside it — mean,
    sigma and yield for a Gaussian, the Gaussian term's own three numbers and the rest of the
    model by name for a numbered sum, chi2/ndf with either.

    Fitted quietly (:data:`FIT_OPTION`): this is a page served to somebody, and Minuit's
    banner on the server's console for every click would be noise nobody can turn off.
    """
    ends = region(window)
    fitted = viewer.fit(
        str(expression), str(model), fit_range=ends, option=FIT_OPTION,
        bins=_bins(bins), low=_number(low), high=_number(high),
    )
    figure = _pictured([fitted.histogram, fitted.function])
    if ends is not None:
        _shade(figure, ends)
    return _selectable(figure), table_html(fitted.summary())


def sideband_panel(
    viewer: TTreeViewer,
    expression: str,
    window: Any,
    sidebands: Any = None,
    model: str = "expo",
    bins: Any = None,
    low: Any = None,
    high: Any = None,
) -> tuple[dict[str, Any], str]:
    """The side-band study: the background fitted to the bins outside the window, drawn over
    the distribution, the window shaded, and observed, expected and signal beside it."""
    ends = _window(window)
    study = viewer.sideband(
        str(expression), ends, str(model), sidebands=sidebands,
        bins=_bins(bins), low=_number(low), high=_number(high),
    )
    figure = _pictured([study.histogram, study.sides])
    _shade(figure, ends)
    rows = {
        "observed": study.observed,
        "expected": study.expected,
        "signal": study.signal,
        "model": str(model),
    }
    return _selectable(figure), table_html(rows)


def subtract_panel(
    viewer: TTreeViewer,
    target: str,
    expression: str,
    window: Any,
    sidebands: Any = None,
    model: str = "expo",
    bins: Any = None,
    low: Any = None,
    high: Any = None,
) -> tuple[dict[str, Any], str]:
    """The side-band subtraction of another branch: ``target`` in the window, less the
    background's own share of it taken from the side bands, and the scale that was taken off
    it — the background-subtracted distribution of a branch the peak was not fitted to."""
    ends = _window(window)
    made = viewer.subtract(
        str(target), str(expression), ends, sidebands=sidebands, model=str(model),
        bins=_bins(bins), low=_number(low), high=_number(high),
    )
    figure = _pictured([made.histogram])
    figure.update_layout(
        title={"text": f"{target} in the window less {made.scale:.3g} times the side bands"}
    )
    rows = {
        "target": str(target),
        "scale": made.scale,
        "window entries": float(np.sum(made.signal_region.values())),
        "side-band entries": float(np.sum(made.sideband_region.values())),
    }
    return _selectable(figure), table_html(rows)


def studied(
    action: Any,
    viewer: TTreeViewer,
    expression: Any,
    model: Any,
    target: Any,
    window: Any,
    bins: Any = None,
    low: Any = None,
    high: Any = None,
    side_low: Any = None,
    side_high: Any = None,
) -> tuple[dict[str, Any], str, str]:
    """The study the pressed button asked for: its figure, its table, and the status line.

    ``action`` is the id of the button, so one function answers for all three studies —
    they share the model, the branch, the region and the binning boxes, and a page that gave
    each of them its own copy of those would let the panel show one study's boxes with
    another's answer.
    """
    if action == "fit-peak":
        figure, table = peak_panel(viewer, str(expression), str(model), window, bins, low, high)
        ends = region(window)
        over = "" if ends is None else f" over {ends[0]:.6g} to {ends[1]:.6g}"
        return figure, table, f"fitted {model} to {expression}{over}"
    if action == "side-band":
        figure, table = sideband_panel(
            viewer, str(expression), window, named_bands(side_low, side_high), str(model),
            bins, low, high,
        )
        ends = region(window) or (0.0, 0.0)
        return figure, table, f"side band of {expression} in {ends[0]:.6g} to {ends[1]:.6g}"
    if action == "subtract":
        figure, table = subtract_panel(
            viewer, str(target), str(expression), window, named_bands(side_low, side_high),
            str(model), bins, low, high,
        )
        return figure, table, f"subtracted {target} in the window under {expression}"
    raise UnsupportedFeatureError(
        "the study panel's three buttons each ask for one study and none of them was pressed; "
        "press fit peak, side band or subtract"
    )


def compare_figure(
    viewer: TTreeViewer, columns: Any = None, cut: str | None = None, baseline: str = ""
) -> dict[str, Any]:
    """The comparison: every numeric column before and after the cut as small multiples, each
    normalised, the most sculpted first — the look that says which branch a selection moved,
    and how far, without a plot per column.

    After the cut is either the viewer's live selection or the ``cut`` asked for; ``before``
    is drawn under ``baseline``, which is no cut at all by default.
    """
    found = viewer.compare(columns, cut, baseline)
    if not found:
        raise UnsupportedFeatureError(
            "a comparison draws every numeric column before and after the cut, and this tree "
            "holds none: a column of one number per entry is what a comparison is made of"
        )
    return _multiples(list(found.items())[:MAX_PANELS])


def n_minus_one_figure(
    viewer: TTreeViewer,
    name: str,
    expression: str,
    bins: Any = None,
    low: Any = None,
    high: Any = None,
) -> dict[str, Any]:
    """N-1: the expression drawn under every switched-on cut except ``name`` — the plot that
    says where that cut belongs, because the shape the cut itself moves is what is left to
    see."""
    if not str(name).strip():
        raise UnsupportedFeatureError(
            "N-1 draws a column under every switched-on cut except one, and no cut is chosen; "
            "choose the cut whose effect on the shape you want to see"
        )
    if not str(expression).strip():
        raise UnsupportedFeatureError(
            "N-1 draws a column, and no expression is typed in the plot pane; type one, or press "
            "plot first and it will be the expression that is already drawn"
        )
    drawn = viewer.n_minus_one(
        str(name), str(expression),
        bins=_bins(bins), low=_number(low), high=_number(high), record=False,
    )
    return _selectable(_pictured([drawn]))


def compared(
    viewer: TTreeViewer, name: Any, expression: Any
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Both halves of the comparison pane — every branch's small multiples, and N-1 for the
    cut chosen — each answered on its own account.

    The two are separate looks, so a cut that cannot be drawn as N-1 yet must not blank the
    comparison the reader pressed for: the half that refused leaves its own sentence on the
    status line, and the other half is still on the page.
    """
    figure, said = attempt(lambda: (compare_figure(viewer), "compared every numeric column"), {})
    n_minus_one, also = attempt(
        lambda: (
            n_minus_one_figure(viewer, str(name or ""), str(expression or "")),
            f"N-1 for {name}",
        ),
        {},
    )
    return figure, n_minus_one, _together(said, also)


def _together(*said: str) -> str:
    """Two answers on one status line, a refusal first: a refusal is why a panel is empty, and
    saying what did work before it would bury the reason."""
    refused_first = [one for one in said if one.startswith(REFUSED)]
    return "; ".join(refused_first) or "; ".join(one for one in said if one)


# -- the drawing ---------------------------------------------------------------------------


def _pictured(objects: Iterable[Any]) -> Any:
    """The objects drawn on one plotly figure, in the order given: the histogram, then the
    fitted curve or the background's graph over it, as ROOT's ``SAME`` option draws them."""
    figure: Any = None
    for at, obj in enumerate(objects):
        figure = plot(obj, ax=figure, backend="plotly", option="" if at == 0 else "SAME")
    return figure


def _shade(figure: Any, ends: Region) -> None:
    """The range a study read over, shaded under its picture: the fit range of a peak, or the
    window a side band counts — so the picture says which bins the number came from."""
    figure.add_vrect(
        x0=float(ends[0]), x1=float(ends[1]), fillcolor="orange", opacity=0.15, line_width=0
    )


def _selectable(figure: Any) -> dict[str, Any]:
    """The figure as the JSON a page takes, with box-select armed along x."""
    figure.update_layout(dragmode="select", selectdirection="h")
    drawn: dict[str, Any] = dict(figure.to_dict())
    return drawn


def _multiples(panels: Sequence[tuple[str, Comparison]]) -> dict[str, Any]:
    """One tile a column, its two distributions overlaid and each normalised, the distance in
    the tile's title: a cut changes a distribution's shape, and the counts it removed are the
    same number on every panel, so normalising is what lets a reader compare shapes at all."""
    from plotly.subplots import make_subplots

    across = min(MAX_COLUMNS, len(panels))
    down = math.ceil(len(panels) / across)
    figure = make_subplots(
        rows=down,
        cols=across,
        subplot_titles=[f"{name} d={found.distance:.3g}" for name, found in panels],
    )
    for at, (_, found) in enumerate(panels):
        row, column = divmod(at, across)
        for histogram, colour, label in (
            (found.before, "grey", "before"),
            (found.after, "crimson", "after"),
        ):
            figure.add_trace(
                _shape(histogram, colour, label, legend=at == 0),
                row=row + 1,
                col=column + 1,
            )
    figure.update_layout(dragmode="select", selectdirection="h")
    drawn: dict[str, Any] = dict(figure.to_dict())
    return drawn


def _shape(histogram: Any, colour: str, label: str, legend: bool = False) -> Any:
    """One distribution as a step line normalised to unit area, drawn as ROOT draws a histogram
    the eye can follow from bin to bin rather than as a staircase of points."""
    import plotly.graph_objects as go

    edges = np.asarray(histogram.edges(), dtype=float)
    values = np.asarray(histogram.values(), dtype=float)
    total = float(values.sum())
    heights = values / total if total > 0 else values
    return go.Scatter(
        x=np.repeat(edges, 2)[1:-1],
        y=np.repeat(heights, 2),
        mode="lines",
        line={"color": colour, "shape": "hv", "width": 1},
        name=label,
        showlegend=legend,
    )


# -- the boxes -----------------------------------------------------------------------------


def _number(text: Any) -> float | None:
    """A box's text as a number, or ``None`` when it is empty: an empty binning box means the
    engine chooses, which is the binning the draw would have booked anyway."""
    if text is None or not str(text).strip():
        return None
    try:
        return float(str(text).strip())
    except ValueError:
        raise UnsupportedFeatureError(
            f"a binning box holds a number and {str(text)!r} is not one; clear the box to let the "
            "engine choose the binning, or type a number"
        ) from None


def _bins(text: Any) -> int | None:
    """A bin count as the engine takes it, refused when it is not a whole number of bins."""
    count = _number(text)
    if count is None:
        return None
    if count < 1 or count != int(count):
        raise UnsupportedFeatureError(
            f"a histogram is a whole number of bins and {text!r} is not one; type a count of one "
            "or more, or clear the box to let the engine choose"
        )
    return int(count)


def named_bands(low: Any, high: Any) -> Any:
    """The side bands the two boxes name, or ``None`` for everything outside the window.

    A study that names no bands takes every bin outside the window as its background; naming
    one band instead is how a reader says "fit the background only where it is clean", and it
    takes both ends: half a band is no band.
    """
    if not str(low or "").strip() and not str(high or "").strip():
        return None
    ends = region([low, high])
    if ends is None:
        raise UnsupportedFeatureError(
            f"a side band is two numbers and {low!r} to {high!r} is not one; give both ends, or "
            "clear both boxes to fit the background outside the window"
        )
    return [ends]


def _window(window: Any) -> Region:
    """The window a study reads off, refused when nothing is selected on the plot: every
    side-band study reads one, and the box-select is where the page gets it."""
    ends = region(window)
    if ends is None:
        raise UnsupportedFeatureError(
            "a side-band study reads a window and no region is selected on the plot; drag across "
            "the plot to select one, then press the study's button again"
        )
    return ends
