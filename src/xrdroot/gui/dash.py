"""``serve``: a Dash app around one object, so an analysis can be a URL.

Plotly's figure already describes itself as JSON, which is what Dash needs to show it.
So the adapter is small: the figure is built exactly as ``.plot(backend="plotly")``
builds it, and Dash is asked to serve it. Nothing here imports Dash until a caller
serves something, and the refusal names the extra when it is absent - a headless CI
never needs it, and an interactive session gets a sentence rather than an ImportError.

Editing is deliberately not here: Dash's callbacks would have to round-trip through
this project's style objects to mean anything, and that is stage 4 of the plan in
``docs/architecture/how-xrdroot-renders-and-what-plotly-and-qt-could-add.md``. What
is here is the serving half, which is the part a URL actually needs.
"""

from __future__ import annotations

from typing import Any

from ..errors import UnsupportedFeatureError

__all__ = ["figure_json", "serve"]

#: What the refusal says when Dash is missing.
INSTALL = "pip install xrdroot[gui]"


def figure_json(obj: Any, option: str = "", **style: Any) -> str:
    """``obj`` drawn by plotly, as the JSON a Dash figure takes."""
    from ..plot import plot

    figure = plot(obj, backend="plotly", option=option, **style)
    return str(figure.to_json())


def serve(obj: Any, port: int = 8050, option: str = "", **style: Any) -> Any:
    """Serve ``obj`` at ``http://127.0.0.1:<port>``, and hand back the running app."""
    try:
        from dash import Dash, html
        from dash import dcc as dash_core
    except ImportError:
        raise UnsupportedFeatureError(
            "serving a plot as a page needs Dash, which xrdroot does not install by "
            f"default: {INSTALL}. Without it a picture can still be a file - "
            "xrdroot.plot.write_html(obj, 'plot.html') writes the same figure."
        ) from None
    app = Dash(__name__)
    app.layout = html.Div([dash_core.Graph(figure=_figure(obj, option, style))])  # type: ignore[attr-defined]
    return app


def _figure(obj: Any, option: str, style: dict[str, Any]) -> Any:
    """The plotly figure the app shows, built once at layout time."""
    from ..plot import plot

    return plot(obj, backend="plotly", option=option, **style)
