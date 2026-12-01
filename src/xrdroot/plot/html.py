"""``write_html``: a picture as an HTML file, so an analysis can be a URL.

ROOT's plot is a raster: a canvas becomes a PNG or a PDF and that is the end of it.
Every backend here already returns its own object, and plotly's can serialise itself,
so the extra step is one call: draw the object exactly as :func:`~.plot.plot` would,
then write what the backend says an HTML page is. The figure keeps its hover labels,
zoom and legend toggles, which is the part a raster cannot carry. What plotly's own
``to_html`` writes with ``include_plotlyjs="cdn"`` is a fragment, so the result embeds
in a notebook, a report or a Dash layout without a second templating step.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..errors import UnsupportedFeatureError
from . import backends, build

__all__ = ["html_of", "write_html"]

#: The backends whose figure can say what its HTML is.
HTML_BACKENDS = ("plotly",)


def html_of(obj: Any, option: str = "", *, backend: str = "plotly", **style: Any) -> str:
    """``obj`` drawn by ``backend`` and returned as the HTML that shows it."""
    name, module = backends.backend(backend)
    if name not in HTML_BACKENDS or not hasattr(module, "html"):
        raise UnsupportedFeatureError(
            f"the {name} backend cannot write HTML: {', '.join(HTML_BACKENDS)} can, because "
            "its figures serialise themselves. Draw with backend='plotly' for a page, or "
            "use .plot() and save the figure the library itself returns."
        )
    picture = build.picture(obj, option, style)
    return str(module.html(picture))


def write_html(obj: Any, path: Any = None, option: str = "", *, backend: str = "plotly",
               **style: Any) -> str:  # fmt: skip
    """Draw ``obj`` and write the HTML to ``path``, or return it when no path is given."""
    page = html_of(obj, option, backend=backend, **style)
    if path is not None:
        Path(path).write_text(page, encoding="utf-8")
    return page
