"""Eve's 3D elements, drawn with plotly: a figure a browser turns round.

An ``TEveArrow`` was placed with ``SetV`` and sized with ``SetLength``; what a viewer shows is a
figure of those positions. plotly draws it as a scatter3d and hands back a page that rotates,
zooms and hovers without a GL context of our own.
"""

from __future__ import annotations

from typing import Any

__all__ = ["available", "render"]

#: ROOT's colour indices -> the CSS colours they name, for the ones a tutorial uses.
COLORS = {1: "black", 2: "red", 3: "green", 4: "blue", 5: "yellow", 6: "magenta", 7: "cyan"}


def available() -> bool:
    """True when plotly is installed, which is what draws the figure."""
    import importlib.util

    return importlib.util.find_spec("plotly") is not None


def _colour(element: Any) -> str:
    """The CSS colour for an element, black when its index is not in ROOT's first seven."""
    return COLORS.get(int(getattr(element, "_color", 1)), COLORS[1])


def render(elements: Any, path: str, title: str = "Eve") -> str:
    """Write the elements as a rotating 3D figure, returning the path written."""
    from plotly.graph_objects import Figure, Scatter3d

    figure = Figure()
    for element in elements:
        x, y, z = getattr(element, "_v", (0.0, 0.0, 0.0))
        figure.add_trace(Scatter3d(
            x=[x], y=[y], z=[z], mode="markers",
            marker={"size": 4 + 2 * float(getattr(element, "_radius", 0.0)),
                    "color": _colour(element)},
            name=str(getattr(element, "ClassName", "")),
        ))
    figure.update_layout(title=title, scene={"aspectmode": "data"})
    figure.write_html(path, include_plotlyjs="cdn")
    return path
