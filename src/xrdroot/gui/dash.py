"""``serve``: a Dash app around one object, so an analysis can be a URL.

Plotly's figure already describes itself as JSON, which is what Dash needs to show it,
so the adapter is small: the figure is built exactly as ``.plot(backend="plotly")``
builds it, and Dash is asked to serve it. The page is a plot and a text box; typing a
ROOT draw option into the box redraws the figure through the same ``Picture`` the file
and the Qt window use - the browser sends an option, this project draws it.

Nothing imports Dash until a caller serves something, and the refusal names the extra
when it is absent, so a headless CI never needs it.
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
    """Serve ``obj`` at ``http://127.0.0.1:<port>``, and hand back the running app.

    The option box is the interactive half: it re-draws through ``_figure``, so what a
    browser picks is the same picture the command line would draw.
    """
    try:
        from dash import Dash, Input, Output, callback, html
        from dash import dcc as dash_core
    except ImportError:
        raise UnsupportedFeatureError(
            "serving a plot as a page needs Dash, which xrdroot does not install by "
            f"default: {INSTALL}. Without it a picture can still be a file - "
            "xrdroot.plot.write_html(obj, 'plot.html') writes the same figure."
        ) from None
    app = Dash(__name__)
    app.layout = html.Div([
        dash_core.Graph(id="picture", figure=_figure(obj, option, style)),
        dash_core.Input(id="option", value=option, type="text"),
    ])  # fmt: skip

    @callback(Output("picture", "figure"), Input("option", "value"))  # type: ignore[untyped-decorator]
    def _redraw(chosen: str) -> Any:
        """The callback: the option the browser typed, drawn afresh."""
        return _figure(obj, chosen or "", style)

    return app


def _figure(obj: Any, option: str, style: dict[str, Any]) -> Any:
    """The plotly figure the app shows, built once at layout time and on every redraw."""
    from ..plot import plot

    return plot(obj, backend="plotly", option=option, **style)
