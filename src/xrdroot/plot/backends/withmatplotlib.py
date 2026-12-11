"""Compatibility alias to standalone ``pymultiplot.backends.withmatplotlib``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.backends.withmatplotlib import (
    DRAWN as DRAWN,
)
from pymultiplot.backends.withmatplotlib import (
    joined as joined,
)
from pymultiplot.backends.withmatplotlib import (
    panels as panels,
)
from pymultiplot.backends.withmatplotlib import (
    render as render,
)
from pymultiplot.backends.withmatplotlib import (
    svg as svg,
)

from .. import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["joined", "panels", "render", "svg"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.backends.withmatplotlib")
