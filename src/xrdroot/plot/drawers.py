"""Compatibility alias to standalone ``pymultiplot.drawers``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.drawers import (
    NOT_DRAW as NOT_DRAW,
)
from pymultiplot.drawers import (
    attached as attached,
)
from pymultiplot.drawers import (
    default_graph as default_graph,
)
from pymultiplot.drawers import (
    efficiency as efficiency,
)
from pymultiplot.drawers import (
    function as function,
)
from pymultiplot.drawers import (
    graph as graph,
)
from pymultiplot.drawers import (
    graph_titles as graph_titles,
)
from pymultiplot.drawers import (
    held as held,
)
from pymultiplot.drawers import (
    histogram as histogram,
)
from pymultiplot.drawers import (
    kind_of as kind_of,
)
from pymultiplot.drawers import (
    titles as titles,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = [
    "NOT_DRAW",
    "attached",
    "default_graph",
    "efficiency",
    "function",
    "graph",
    "graph_titles",
    "held",
    "histogram",
    "kind_of",
    "titles",
]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.drawers")
