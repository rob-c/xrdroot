"""Compatibility alias to standalone ``pyfit.graph2d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.graph2d import (
    GRAPHS2D as GRAPHS2D,
)
from pyfit.graph2d import (
    UNSET as UNSET,
)
from pyfit.graph2d import (
    Graph2D as Graph2D,
)
from pyfit.graph2d import (
    members as members,
)

from . import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['GRAPHS2D', 'Graph2D']

_sys.modules[__name__] = _importlib.import_module("pyfit.graph2d")
