"""The tree viewer in a browser: the grid, the cut box and the plot, on one page.

A spreadsheet is a page, not a window: it works wherever a browser is, and a table of
rows is exactly what HTML was for. This face is a thin one over
:class:`xrdroot.treeview.TTreeViewer` — the grid is a page of rows the engine reads
windowed, the plot is the engine's ``plot()`` as the plotly figure Dash already shows,
and the cut box is the engine's live ``cut``. One callback redraws all three, so the
grid and the plot cannot disagree about what is selected.

Nothing imports Dash until a viewer is served, and the refusal names the extra when
it is absent, so a headless CI never needs it — the grid and the figure are plain
functions that work without Dash at all.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..treeview import TTreeViewer
from .dash import figure_json as _dash_figure_json

__all__ = ["figure_json", "grid_html", "serve"]

#: How many rows one page of the grid holds; the rest is one window away.
ROWS = 50

#: What the refusal says when Dash is missing.
INSTALL = "pip install xrdroot[gui]"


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
    """One page of the grid as an HTML table, each column's type in its header."""
    page = viewer.page(start, start + int(rows), columns)
    head = "".join(
        f'<th>{name}<span class="t">{_type_of(viewer, name)}</span></th>' for name in page
    )
    counts = [len(values) for values in page.values()]
    body = "".join(
        "<tr>"
        + "".join(f"<td>{_cell(values[at])}</td>" for values in page.values())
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


def _count(viewer: TTreeViewer, start: int = 0, rows: int = ROWS) -> str:
    """The status line: which rows the page shows, of the grid's full height."""
    stop = min(start + int(rows), len(viewer))
    said = f"rows {start}-{stop} of {len(viewer)} entries"
    return said + (f", cut {viewer.cut!r}" if viewer.cut else "")


def _first(viewer: TTreeViewer) -> str:
    """The first column's name, the expression the page opens with; empty with none."""
    columns = viewer.columns()
    return columns[0].name if columns else ""


def serve(viewer: TTreeViewer, port: int = 8050) -> Any:
    """Serve the viewer at ``http://127.0.0.1:<port>``, and hand back the app.

    One callback redraws the whole page: the expression typed, the cut typed and the
    page asked for — because the grid and the plot are one selection, they move
    together or the viewer would lie about one of them.
    """
    try:
        from dash import Dash, Input, Output, callback, html
        from dash import dcc as dash_core
    except ImportError:
        raise UnsupportedFeatureError(
            "serving a tree viewer as a page needs Dash, which xrdroot does not install by "
            f"default: {INSTALL}. Without it the viewer still answers in Python - "
            "page with viewer[10:20], plot with viewer.plot('x'), print with viewer.text()."
        ) from None
    app = Dash(__name__)
    figure: Any = figure_json(viewer, _first(viewer)) or {}
    app.layout = html.Div([
        dash_core.Graph(id="plot", figure=figure),
        dash_core.Input(id="expression", value=_first(viewer), type="text"),
        dash_core.Input(id="cut", value=viewer.cut, type="text"),
        dash_core.Input(id="start", value=0, type="number"),
        html.Div(id="grid", children=grid_html(viewer)),
        html.Div(id="count", children=_count(viewer)),
    ])  # fmt: skip

    @callback(
        Output("plot", "figure"), Output("grid", "children"), Output("count", "children"),
        Input("expression", "value"), Input("cut", "value"), Input("start", "value"),
    )  # type: ignore[untyped-decorator]
    def _redraw(expression: str, cut: str, start: Any) -> Any:
        """The page's one callback: the expression, the cut and the window, redrawn together."""
        viewer.cut = str(cut or "")
        begin = max(int(start or 0), 0)
        figure_of: Any = figure_json(viewer, str(expression or _first(viewer))) or {}
        return figure_of, grid_html(viewer, begin), _count(viewer, begin)

    return app
