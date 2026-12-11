"""Compatibility alias to standalone ``pycanvas.latexscan``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.latexscan import (
    ABOVE as ABOVE,
)
from pycanvas.latexscan import (
    GREEK as GREEK,
)
from pycanvas.latexscan import (
    SPECIAL as SPECIAL,
)
from pycanvas.latexscan import (
    Found as Found,
)
from pycanvas.latexscan import (
    LatexError as LatexError,
)
from pycanvas.latexscan import (
    check as check,
)
from pycanvas.latexscan import (
    scan as scan,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["ABOVE", "Found", "GREEK", "LatexError", "SPECIAL", "check", "scan"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.latexscan")
