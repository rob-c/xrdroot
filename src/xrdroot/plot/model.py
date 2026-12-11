"""Compatibility alias to standalone ``pymultiplot.model``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.model import (
    Area as Area,
)
from pymultiplot.model import (
    Band as Band,
)
from pymultiplot.model import (
    Bars as Bars,
)
from pymultiplot.model import (
    Boxes as Boxes,
)
from pymultiplot.model import (
    Cloud as Cloud,
)
from pymultiplot.model import (
    Contour as Contour,
)
from pymultiplot.model import (
    Curve as Curve,
)
from pymultiplot.model import (
    Frame as Frame,
)
from pymultiplot.model import (
    Labels as Labels,
)
from pymultiplot.model import (
    Layer as Layer,
)
from pymultiplot.model import (
    Look as Look,
)
from pymultiplot.model import (
    Mesh as Mesh,
)
from pymultiplot.model import (
    Picture as Picture,
)
from pymultiplot.model import (
    Points as Points,
)
from pymultiplot.model import (
    Steps as Steps,
)
from pymultiplot.model import (
    Surface as Surface,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = [
    "Area",
    "Band",
    "Bars",
    "Boxes",
    "Cloud",
    "Contour",
    "Curve",
    "Frame",
    "Labels",
    "Layer",
    "Look",
    "Mesh",
    "Picture",
    "Points",
    "Steps",
    "Surface",
]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.model")
