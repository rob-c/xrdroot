"""The tree viewer in a browser: the analysis workbench, on one page.

A spreadsheet is a page, not a window: it works wherever a browser is, and a table of rows is
exactly what HTML was for. This face is a thin one over
:class:`xrdroot.treeview.TTreeViewer` — the grid is a page of rows the engine reads
windowed, the plot is the engine's ``plot()`` as the plotly figure Dash already shows, the
cut list is the engine's cuts by name, and every study is the engine's own verb.

The page is a workbench rather than a viewer: drag a region on the plot and it is the window
a side band reads or the range a peak is fitted over; type a cut and keep it under a name,
switch it off and watch the flow beside it change; compare every branch before and after the
selection as small multiples; and export the whole session as a ROOT macro that replays it,
plus the entries that pass. What is pressed on purpose — Plot, Fit peak, Side band, Subtract,
Save pass — records a step, so the macro replays exactly what was done; what is merely
dragged while looking records nothing.

Everything the page shows is a plain function in :mod:`xrdroot.gui.workbench` and
:mod:`xrdroot.gui.studies`, which need no Dash and are tested without it. Nothing imports
Dash until a viewer is served, and the refusal names the extra when it is absent, so a
headless CI never needs it.
"""

from __future__ import annotations

import html
from typing import Any, NamedTuple

import numpy as np

from ..errors import UnsupportedFeatureError
from ..treeview import TTreeViewer
from .dash import figure_json as _dash_figure_json
from .studies import compared, plot_figure, studied
from .workbench import (
    MODELS,
    NO_REGION,
    attempt,
    cut_list,
    cut_options,
    cutflow_figure,
    cuts_html,
    enabled_names,
    macro_download,
    numeric,
    region,
    saved,
)

__all__ = ["figure_json", "grid_html", "serve"]

#: How many rows one page of the grid holds; the rest is one window away.
ROWS = 50

#: What the refusal says when Dash is missing.
INSTALL = "pip install xrdroot[gui]"


class _Dash(NamedTuple):
    """Dash's pieces, gathered once: what the page is built out of and what its callbacks are
    registered with, so the wiring below reads as the page it describes."""

    Dash: Any
    html: Any
    dcc: Any
    Input: Any
    Output: Any
    State: Any
    callback: Any
    ctx: Any


def figure_json(viewer: TTreeViewer, expression: str, cut: str | None = None) -> str:
    """The plot of one gesture — ``expression`` drawn as the engine books it — as the
    JSON a Dash figure takes, which is also the JSON any page takes."""
    return _dash_figure_json(viewer.plot(str(expression), cut)) if str(expression).strip() else ""


def _cell(value: Any) -> str:
    """One value as the grid shows it: a number printed, a string as it is, an array
    as its first items, and a long array with the count of the rest."""
    if value is None:
        return "—"
    if isinstance(value, bool | np.bool_):
        return "1" if value else "0"
    if isinstance(value, str):
        return value
    if isinstance(value, float | np.floating):
        return f"{float(value):.9g}"
    if isinstance(value, int | np.integer):
        return str(int(value))
    return _array(value)


def _array(value: Any) -> str:
    """An array column's entry: its first three items, then how many more it holds."""
    held = list(value)
    shown = ", ".join(_cell(one) for one in held[:3])
    rest = len(held) - 3
    return f"[{shown} +{rest} more]" if rest > 0 else f"[{shown}]"


def grid_html(viewer: TTreeViewer, start: int = 0, rows: int = ROWS,
              columns: Any = None) -> str:
    """One page of the grid as an HTML table, each column's type escaped in its header."""
    page = viewer.page(start, start + int(rows), columns)
    types = {column.name: column.type for column in viewer.columns()}
    head = "".join(
        f'<th>{html.escape(str(name))}'
        f'<span class="t">{html.escape(types.get(name, "?"))}</span></th>'
        for name in page
    )
    counts = [len(values) for values in page.values()]
    body = "".join(
        "<tr>"
        + "".join(f"<td>{html.escape(_cell(values[at]))}</td>" for values in page.values())
        + "</tr>"
        for at in range(min(counts) if counts else 0)
    )
    return f'<table class="grid"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def _type_of(viewer: TTreeViewer, name: str) -> str:
    """The column's type, as the header shows it; ``?`` where the viewer does not list it."""
    for column in viewer.columns():
        if column.name == name:
            return column.type
    return "?"


def _count(viewer: TTreeViewer, start: int = 0, rows: int = ROWS,
           selection: Any = None) -> str:
    """The status line: which rows the page shows, of the grid's full height, and the
    selection it answers to — the page's own store of it, which is the viewer's live cut.

    The selection is taken from the store rather than from the viewer alone so that the
    count is redrawn by the same thing that redraws the plot: a cut switched off or a cut
    typed changes the store, and the count answers with it.
    """
    stop = min(start + int(rows), len(viewer))
    chosen = viewer.cut if selection is None else str(selection)
    said = f"rows {start}-{stop} of {len(viewer)} entries"
    return said + (f", cut {chosen!r}" if chosen else "")


def _first(viewer: TTreeViewer) -> str:
    """The first column's name, the expression the page opens with; empty with none."""
    columns = viewer.columns()
    return columns[0].name if columns else ""


def _plotted(viewer: TTreeViewer, expression: Any, recorded: bool) -> str:
    """What the status line says after a plot: the branch, the selection it answered to, and
    whether the gesture became a step the exported macro will replay."""
    said = f"plotted {expression}" + (f" under {viewer.cut}" if viewer.cut else "")
    return said + (", recorded for the export" if recorded else "")


def page_around(start: int, back: Any, forward: Any, entries: int, rows: int = ROWS) -> int:
    """The first row a page shows after the buttons: one window on, and never past the last
    page that still holds a row — so pressing next at the end leaves the last rows in view
    rather than an empty table."""
    moved = (1 if forward else 0) - (1 if back else 0)
    return max(0, min(int(start or 0) + moved * int(rows), max(0, entries - int(rows))))


# -- the page, piece by piece ---------------------------------------------------------------


def _dash() -> _Dash:
    """Dash, imported when a page is served and never at import, so a headless run needs it
    not — or the refusal naming the extra that installs it."""
    try:
        from dash import Dash, Input, Output, State, callback, ctx, html
        from dash import dcc as dash_core
    except ImportError:
        raise UnsupportedFeatureError(
            "serving a tree viewer as a page needs Dash, which xrdroot does not install by "
            f"default: {INSTALL}. Without it the viewer still answers in Python - "
            "page with viewer[10:20], plot with viewer.plot('x'), print with viewer.text()."
        ) from None
    return _Dash(Dash, html, dash_core, Input, Output, State, callback, ctx)


def _flow(viewer: TTreeViewer) -> dict[str, Any]:
    """The cut flow as the page opens with it: a viewer with no cut kept yet has no flow to
    draw and still has a page to show, so the refusal is answered here rather than raised."""
    try:
        return cutflow_figure(viewer)
    except UnsupportedFeatureError:
        return {"data": [], "layout": {}}


def _picked(viewer: TTreeViewer) -> str | None:
    """The cut the list's menu opens on: the first kept, or nothing when the list is empty."""
    kept = [cut.name for cut in viewer.cuts]
    return kept[0] if kept else None


def _plot_pane(dash: _Dash, viewer: TTreeViewer) -> Any:
    """The plot pane: the expression and its binning, the picture a region is dragged on, and
    the region itself kept where every study reads its window from."""
    return dash.html.Div([
        dash.html.Div("plot", className="title"),
        dash.dcc.Input(id="expression", value=_first(viewer), type="text", debounce=True,
                       placeholder="expression"),
        dash.dcc.Input(id="bins", value="", type="text", debounce=True, placeholder="bins"),
        dash.dcc.Input(id="low", value="", type="text", debounce=True, placeholder="low"),
        dash.dcc.Input(id="high", value="", type="text", debounce=True, placeholder="high"),
        dash.html.Button("plot", id="record-plot", n_clicks=0),
        dash.dcc.Graph(id="plot", figure=plot_figure(viewer, _first(viewer))),
        dash.dcc.Store(id="region", data=None),
        dash.html.Div(id="region-text", children=NO_REGION),
        dash.html.Div(id="status-plot", children="ready"),
    ], className="pane")  # fmt: skip


def _cut_pane(dash: _Dash, viewer: TTreeViewer) -> Any:
    """The cut pane: the box a cut is tried in, the name it is kept under, the list with its
    checkboxes and its two menus, and the flow beside it.

    The pane also holds the page's memory of the selection. ``selection`` is the live cut,
    which the plot and the grid are drawn under; ``scratch`` is the cut box's own text, and
    it is a store because the box cannot be both an Input and an Output of one callback —
    Dash refuses a component that writes what it reads. So the box writes ``scratch``, the
    cut list's callback reads it and gives it to the viewer, and that same callback writes
    the joined ``selection``. Typing a cut and switching a kept cut off then travel one road
    to the page, and the picture and the count follow both.
    """
    return dash.html.Div([
        dash.html.Div("cuts", className="title"),
        dash.dcc.Input(id="cut", value=viewer.scratch, type="text", debounce=True,
                       placeholder="the cut being tried"),
        dash.dcc.Input(id="cut-name", value="", type="text", placeholder="name"),
        dash.html.Button("add", id="add-cut", n_clicks=0),
        dash.dcc.Checklist(id="cut-on", options=cut_options(viewer), value=enabled_names(viewer)),
        dash.dcc.Dropdown(id="cut-pick", options=cut_options(viewer), value=_picked(viewer)),
        dash.html.Button("remove", id="remove-cut", n_clicks=0),
        dash.html.Button("up", id="move-up", n_clicks=0),
        dash.html.Button("down", id="move-down", n_clicks=0),
        dash.html.Div(id="cuts", children=cuts_html(viewer)),
        dash.dcc.Graph(id="cutflow", figure=_flow(viewer)),
        dash.dcc.Store(id="selection", data=viewer.cut),
        dash.dcc.Store(id="scratch", data=viewer.scratch),
        dash.html.Div(id="status-cuts", children="ready"),
    ], className="pane")  # fmt: skip


def _study_pane(dash: _Dash, viewer: TTreeViewer) -> Any:
    """The study pane: the model, the branch and the side band a study may need, a button a
    study, and one place for whichever study was pressed last to draw and to answer in."""
    targets = numeric(viewer)
    models = [{"label": one, "value": one} for one in MODELS]
    return dash.html.Div([
        dash.html.Div("studies", className="title"),
        dash.dcc.Dropdown(id="model", options=models, value=MODELS[0]),
        dash.dcc.Dropdown(id="target", options=[{"label": one, "value": one} for one in targets],
                          value=targets[0] if targets else None),
        dash.html.Button("fit peak", id="fit-peak", n_clicks=0),
        dash.html.Button("side band", id="side-band", n_clicks=0),
        dash.html.Button("subtract", id="subtract", n_clicks=0),
        dash.dcc.Input(id="side-low", value="", type="text", placeholder="side band low"),
        dash.dcc.Input(id="side-high", value="", type="text", placeholder="side band high"),
        dash.dcc.Graph(id="study", figure={}),
        dash.html.Div(id="study-table"),
        dash.html.Div(id="status-study", children="ready"),
    ], className="pane")  # fmt: skip


def _compare_pane(dash: _Dash, viewer: TTreeViewer) -> Any:
    """The comparison pane: every branch before and after the chosen cut as small multiples,
    and N-1 for a cut that is kept but not yet trusted."""
    return dash.html.Div([
        dash.html.Div("comparison", className="title"),
        dash.dcc.Dropdown(id="compare-cut", options=cut_options(viewer), value=_picked(viewer)),
        dash.html.Button("compare", id="run-compare", n_clicks=0),
        dash.dcc.Graph(id="compare", figure={}),
        dash.dcc.Graph(id="nminus", figure={}),
        dash.html.Div(id="status-compare", children="ready"),
    ], className="pane")  # fmt: skip


def _grid_pane(dash: _Dash, viewer: TTreeViewer) -> Any:
    """The grid of rows, a page at a time, with the window it is showing kept beside it."""
    return dash.html.Div([
        dash.html.Div("rows", className="title"),
        dash.html.Button("previous", id="page-back", n_clicks=0),
        dash.html.Button("next", id="page-next", n_clicks=0),
        dash.dcc.Store(id="page", data=0),
        dash.html.Div(id="grid", children=grid_html(viewer)),
        dash.html.Div(id="count", children=_count(viewer)),
    ], className="pane")  # fmt: skip


def _export_pane(dash: _Dash, viewer: TTreeViewer) -> Any:
    """The export bar: the macro a session is kept as, and the two files that can be written
    where the user says — each with the sentence saying what it wrote."""
    return dash.html.Div([
        dash.html.Div("export", className="title"),
        dash.html.Button("download the macro", id="export-macro", n_clicks=0),
        dash.dcc.Download(id="download"),
        dash.html.Div(id="status-download", children="ready"),
        dash.dcc.Input(id="pass-path", value="pass.root", type="text",
                       placeholder="the pass file's path"),
        dash.html.Button("save pass", id="save-pass", n_clicks=0),
        dash.dcc.Input(id="session-path", value="session.json", type="text",
                       placeholder="the session's path"),
        dash.html.Button("save session", id="save-session", n_clicks=0),
        dash.html.Div(id="status", children="ready"),
    ], className="pane")  # fmt: skip


def _panes(dash: _Dash, viewer: TTreeViewer) -> list[Any]:
    """The sections of the page, in the order a session is worked through: look, cut, study,
    compare, read the rows, keep the result."""
    return [
        _plot_pane(dash, viewer),
        _cut_pane(dash, viewer),
        _study_pane(dash, viewer),
        _compare_pane(dash, viewer),
        _grid_pane(dash, viewer),
        _export_pane(dash, viewer),
    ]


# -- the callbacks: each one a call to a plain function -------------------------------------


def _cut_state(viewer: TTreeViewer) -> tuple[Any, ...]:
    """What the page shows of the cut list: the list, the flow, both menus and the cut box.

    The box holds the scratch — the expression being tried, not yet kept — rather than the
    whole live selection: it is where the next cut is typed, and filling it with the joined
    selection after every kept cut would leave its author re-typing over it.
    """
    options = cut_options(viewer)
    return cuts_html(viewer), _flow(viewer), options, options, viewer.scratch


def _wire(dash: _Dash, viewer: TTreeViewer) -> None:
    """Register the page's nine callbacks.

    Each answers with its own outputs and its own status line, so a refusal lands where the
    reader is looking instead of ending the callback with a traceback: the engine says what it
    cannot do in a full sentence, and that sentence is what the status line shows.

    The selection travels one way round the page: the cut box writes ``scratch``, the cut
    list's callback applies it and writes ``selection``, and the plot and the grid read
    ``selection``. Nothing writes what it reads, which is what Dash asks of a page, and a cut
    switched off and a cut typed both reach the picture and the count.
    """

    @dash.callback(
        dash.Output("scratch", "data"),
        dash.Input("cut", "value"),
    )  # type: ignore[untyped-decorator]
    def _typed(value: Any) -> str:
        """The cut box's text, kept where the cut list's callback reads it.

        The box is debounced, so a cut is carried over when the typing pauses rather than
        on every letter: each keystroke would otherwise be a draw of the whole selection.
        """
        return str(value or "")

    @dash.callback(
        dash.Output("plot", "figure"),
        dash.Output("status-plot", "children"),
        dash.Input("expression", "value"),
        dash.Input("bins", "value"),
        dash.Input("low", "value"),
        dash.Input("high", "value"),
        dash.Input("record-plot", "n_clicks"),
        dash.Input("selection", "data"),
    )  # type: ignore[untyped-decorator]
    def _redrawn(
        expression: Any, bins: Any, low: Any, high: Any, _clicks: Any, selection: Any
    ) -> Any:
        """The picture redrawn as the boxes change — and when the selection does, which is
        what makes a cut switched off or a cut typed visible without pressing anything.

        Only the Plot button records, which is the one difference between looking and making
        a step: a redraw the page started itself is never a step the macro would replay.
        """
        recording = dash.ctx.triggered_id == "record-plot"
        return attempt(
            lambda: (
                plot_figure(viewer, str(expression or ""), bins, low, high, record=recording,
                            cut=None if selection is None else str(selection)),
                _plotted(viewer, expression, recording),
            ),
            {},
        )

    @dash.callback(
        dash.Output("region", "data"),
        dash.Output("region-text", "children"),
        dash.Input("plot", "selectedData"),
    )  # type: ignore[untyped-decorator]
    def _selected(found: Any) -> Any:
        """The region a box-select covered, kept for the studies and said under the plot."""
        ends = region(found)
        if ends is None:
            return None, NO_REGION
        return [ends[0], ends[1]], f"selected {ends[0]:.6g} to {ends[1]:.6g}"

    @dash.callback(
        dash.Output("cuts", "children"),
        dash.Output("cutflow", "figure"),
        dash.Output("cut-pick", "options"),
        dash.Output("cut-on", "options"),
        dash.Output("cut", "value"),
        dash.Output("selection", "data"),
        dash.Output("status-cuts", "children"),
        dash.Input("add-cut", "n_clicks"),
        dash.Input("remove-cut", "n_clicks"),
        dash.Input("move-up", "n_clicks"),
        dash.Input("move-down", "n_clicks"),
        dash.Input("cut-on", "value"),
        dash.Input("scratch", "data"),
        dash.State("cut-name", "value"),
        dash.State("cut-pick", "value"),
    )  # type: ignore[untyped-decorator]
    def _edited(
        _add: Any, _remove: Any, _up: Any, _down: Any, on: Any, scratch: Any,
        name: Any, picked: Any,
    ) -> Any:
        """The cut list's one callback: whichever control fired, the list, the flow, both menus
        and the cut box leave together, so they can never disagree about what is kept — and
        the joined selection leaves with them, which is what the plot and the grid redraw
        under.

        The box is read from its store rather than from the box itself: the box's value is
        this callback's output, and a callback may not write what it reads.
        """
        if dash.ctx.triggered_id == "scratch":
            viewer.cut = str(scratch or "")  # the text typed in the box, being tried
            return (*_cut_state(viewer), viewer.cut, "ready")
        action = dash.ctx.triggered_id
        if action is None:
            return (*_cut_state(viewer), viewer.cut, "ready")

        def _done() -> tuple[Any, ...]:
            said = cut_list(viewer, action, name, scratch, on, picked)
            return (*_cut_state(viewer), viewer.cut, said)

        return attempt(_done, *_cut_state(viewer), viewer.cut)

    @dash.callback(
        dash.Output("study", "figure"),
        dash.Output("study-table", "children"),
        dash.Output("status-study", "children"),
        dash.Input("fit-peak", "n_clicks"),
        dash.Input("side-band", "n_clicks"),
        dash.Input("subtract", "n_clicks"),
        dash.State("expression", "value"),
        dash.State("model", "value"),
        dash.State("target", "value"),
        dash.State("region", "data"),
        dash.State("bins", "value"),
        dash.State("low", "value"),
        dash.State("high", "value"),
        dash.State("side-low", "value"),
        dash.State("side-high", "value"),
    )  # type: ignore[untyped-decorator]
    def _studied(
        fit: Any, band: Any, subtract: Any, expression: Any, model: Any, target: Any,
        window: Any, bins: Any, low: Any, high: Any, side_low: Any, side_high: Any,
    ) -> Any:
        """Whichever of the three study buttons was pressed, drawn and answered in the one
        panel — each press a step the export replays."""
        if not (fit or band or subtract):
            return {}, "", "ready"
        return attempt(
            lambda: studied(
                dash.ctx.triggered_id, viewer, expression, model, target, window, bins, low,
                high, side_low, side_high,
            ),
            {}, "",
        )

    @dash.callback(
        dash.Output("compare", "figure"),
        dash.Output("nminus", "figure"),
        dash.Output("status-compare", "children"),
        dash.Input("run-compare", "n_clicks"),
        dash.State("compare-cut", "value"),
        dash.State("expression", "value"),
    )  # type: ignore[untyped-decorator]
    def _compared(clicks: Any, name: Any, expression: Any) -> Any:
        """The comparison of every branch and N-1 for the chosen cut: two looks, recorded as
        neither, because a comparison says what to cut rather than what was cut."""
        if not clicks:
            return {}, {}, "ready"
        return attempt(lambda: compared(viewer, name, expression), {}, {})

    @dash.callback(
        dash.Output("grid", "children"),
        dash.Output("count", "children"),
        dash.Output("page", "data"),
        dash.Input("page-back", "n_clicks"),
        dash.Input("page-next", "n_clicks"),
        dash.Input("selection", "data"),
        dash.State("page", "data"),
    )  # type: ignore[untyped-decorator]
    def _paged(_back: Any, _forward: Any, selection: Any, start: Any) -> Any:
        """The grid one window back or on, never past the last page that holds a row — and the
        same page again when the selection changed, because the rows are the rows the cut
        keeps.

        Only the two buttons move the window: the selection is an Input too, and counting its
        clicks as a page forward would carry the reader somewhere they never asked to go.
        """
        triggered = dash.ctx.triggered_id
        begin = page_around(int(start or 0), triggered == "page-back",
                            triggered == "page-next", len(viewer))
        return grid_html(viewer, begin), _count(viewer, begin, selection=selection), begin

    @dash.callback(
        dash.Output("download", "data"),
        dash.Output("status-download", "children"),
        dash.Input("export-macro", "n_clicks"),
    )  # type: ignore[untyped-decorator]
    def _downloaded(clicks: Any) -> Any:
        """The macro the session is kept as, written to a temporary file and sent as a download."""
        if not clicks:
            return None, "ready"
        return attempt(lambda: macro_download(viewer, dash.dcc.send_file), None)

    @dash.callback(
        dash.Output("status", "children"),
        dash.Input("save-pass", "n_clicks"),
        dash.Input("save-session", "n_clicks"),
        dash.State("pass-path", "value"),
        dash.State("session-path", "value"),
    )  # type: ignore[untyped-decorator]
    def _kept(pass_clicks: Any, session_clicks: Any, pass_path: Any, session_path: Any) -> Any:
        """The pass or the session written where the box says, and the sentence saying where."""
        if not (pass_clicks or session_clicks):
            return "ready"
        said, = attempt(
            lambda: (saved(viewer, dash.ctx.triggered_id, pass_path, session_path),)
        )
        return said


def serve(viewer: TTreeViewer, port: int = 8050) -> Any:
    """Serve the workbench at ``http://127.0.0.1:<port>``, and hand back the app.

    The page is assembled from the plain functions above and in
    :mod:`xrdroot.gui.workbench` and :mod:`xrdroot.gui.studies`; this imports Dash, lays them
    out and wires the callbacks, and does nothing else — which is what lets the whole page be
    tested without Dash installed. The app is started by whoever holds it: ``xrdroot view``
    runs it on the port it was told, and a test reads the page without starting a server.
    """
    dash = _dash()
    app = dash.Dash(__name__)
    app.layout = dash.html.Div(_panes(dash, viewer), className="workbench")
    _wire(dash, viewer)
    return app
