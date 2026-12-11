"""Compatibility alias to standalone ``pycanvas.latex``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.latex import (
    LatexError as LatexError,
)
from pycanvas.latex import (
    Layout as Layout,
)
from pycanvas.latex import formula_form as formula_form
from pycanvas.latex import (
    paint_latex as paint_latex,
)
from pycanvas.latex import (
    plain_text as plain_text,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["LatexError", "Layout", "paint_latex", "plain_text"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.latex")
