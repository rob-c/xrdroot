"""Eve's 3D elements, drawn with plotly: a figure a browser turns round.

An ``TEveArrow`` was placed with ``SetV`` and sized with ``SetLength``; what a viewer shows is a
figure of those positions. plotly draws it as a scatter3d and hands back a page that rotates,
zooms and hovers without a GL context of our own.
"""

from __future__ import annotations

from typing import Any

import numpy as np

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


def _arrow(element: Any, name: str) -> Any:
    """An arrow as a line from where it was placed to the end of its length."""
    from plotly.graph_objects import Scatter3d

    x, y, z = getattr(element, "_v", (0.0, 0.0, 0.0))
    length = float(getattr(element, "_length", 1.0)) or 1.0
    return Scatter3d(x=[x, x + length], y=[y, y], z=[z, z], mode="lines+markers",
                     line={"color": _colour(element), "width": 4}, name=name)


#: The edges of a cuboid by corner index: the rim, both lids, and the four posts.
_CUBOID_EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4),
                 (0, 4), (1, 5), (2, 6), (3, 7))
#: A corner of a cuboid is the bits of its index over the three axes.
_CUBOID_BITS = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))


def _cuboid(x: float, y: float, z: float, edge: float) -> Any:
    """The eight corners of the cuboid whose corner is ``(x, y, z)`` and edge ``edge``."""
    return np.asarray(_CUBOID_BITS, dtype=np.float64) * edge + np.asarray((x, y, z))


def _box(element: Any, name: str) -> Any:
    """A box as the cuboid mesh whose corner is where it was placed."""
    from plotly.graph_objects import Mesh3d

    x, y, z = (float(v) for v in getattr(element, "_v", (0.0, 0.0, 0.0)))
    edge = float(getattr(element, "_length", 1.0)) or 1.0
    corners = _cuboid(x, y, z, edge)
    ends = np.asarray(_CUBOID_EDGES, dtype=np.int64)
    return Mesh3d(
        x=corners[:, 0], y=corners[:, 1], z=corners[:, 2],
        i=ends[:, 0], j=ends[:, 1], k=ends[:, 1],
        color=_colour(element), opacity=0.5, name=name,
    )


def _markers(element: Any, name: str) -> Any:
    """A digit set's points, or one marker where the element was placed."""
    from plotly.graph_objects import Scatter3d

    digits = getattr(element, "_digits", None)
    if digits:
        return Scatter3d(x=[d[0] for d in digits], y=[d[1] for d in digits],
                         z=[d[2] for d in digits], mode="markers",
                         marker={"size": 4 + 2 * float(getattr(element, "_radius", 0.0)),
                                 "color": _colour(element)}, name=name)
    x, y, z = getattr(element, "_v", (0.0, 0.0, 0.0))
    return Scatter3d(x=[x], y=[y], z=[z], mode="markers",
                     marker={"size": 4 + 2 * float(getattr(element, "_radius", 0.0)),
                             "color": _colour(element)}, name=name)


#: The ROOT Eve class whose name contains the fragment -> the shape it is drawn as.
SHAPES = (("Arrow", _arrow), ("Box", _box), ("Tube", _arrow))


def _trace_for(element: Any) -> Any:
    """The plotly trace for one Eve element, chosen by what kind of element it is."""
    name = str(getattr(element, "ClassName", ""))
    for fragment, shape in SHAPES:
        if fragment in name:
            return shape(element, name)
    return _markers(element, name)


def render(elements: Any, path: str, title: str = "Eve") -> str:
    """Write the elements as a rotating 3D figure, returning the path written."""
    from plotly.graph_objects import Figure

    figure = Figure()
    for element in elements:
        figure.add_trace(_trace_for(element))
    figure.update_layout(title=title, scene={"aspectmode": "data"})
    figure.write_html(path, include_plotlyjs="cdn")
    return path
