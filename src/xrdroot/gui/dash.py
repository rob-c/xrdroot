"""``serve``: a Dash app around one object, so an analysis can be a URL.

Plotly's figure already describes itself as JSON, which is what Dash needs to show it,
so the adapter is small: the figure is built exactly as ``.plot(backend="plotly")``
builds it, and Dash is asked to serve it. The page is the graph, a text box and - when
the picture has an x range to drag - a slider under it: typing a ROOT draw option or
moving the slider redraws the figure through the same ``Picture``, which is the
interactive half - the browser sends an option and a range, this project draws them.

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
    """Serve ``obj`` at ``http://127.0.0.1:<port>``, and hand back the app.

    One callback serves the pad: the option typed and the range dragged both
    redraw through ``_figure``, so what a browser picks is the same picture
    the command line would draw.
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
    figure = _figure(obj, option, style)
    app = Dash(__name__)
    controls = [dash_core.Input(id="option", value=option, type="text")]
    inputs = [Input("option", "value")]
    limits = _extent(figure)
    if limits is not None:
        low, high = limits
        controls.append(
            dash_core.RangeSlider(id="range", min=low, max=high, value=[low, high])
        )  # fmt: skip
        inputs.append(Input("range", "value"))
    app.layout = html.Div([dash_core.Graph(id="picture", figure=figure), *controls])  # fmt: skip

    @callback(Output("picture", "figure"), *inputs)  # type: ignore[untyped-decorator]
    def _redraw(chosen: str, moved: Any = None) -> Any:
        """The one callback a pad gets: the option typed and the range dragged, drawn afresh."""
        asked = dict(style)
        if moved is not None:
            asked["xlim"] = tuple(float(end) for end in moved)
        return _figure(obj, chosen or "", asked)

    return app


def _figure(obj: Any, option: str, style: dict[str, Any]) -> Any:
    """The plotly figure the app shows, built once at layout time and on every redraw."""
    from ..plot import plot

    return plot(obj, backend="plotly", option=option, **style)


def _extent(figure: Any) -> tuple[float, float] | None:
    """The x range the first trace spans - the slider's ends - or None without one."""
    drawn = getattr(figure, "data", ())
    xs = getattr(drawn[0], "x", None) if drawn else None
    if xs is None or len(xs) == 0:
        return None
    return float(xs[0]), float(xs[-1])
