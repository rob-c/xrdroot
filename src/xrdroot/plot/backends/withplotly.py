"""Compatibility alias to standalone ``pymultiplot.backends.withplotly``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.backends.withplotly import (
    html as html,
)
from pymultiplot.backends.withplotly import (
    joined as joined,
)
from pymultiplot.backends.withplotly import (
    panels as panels,
)
from pymultiplot.backends.withplotly import (
    render as render,
)

from .. import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["html", "joined", "panels", "render"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.backends.withplotly")
