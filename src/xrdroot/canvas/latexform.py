"""Compatibility alias to standalone ``pycanvas.latexform``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.latexform import (
    EMPTY as EMPTY,
)
from pycanvas.latexform import (
    Box as Box,
)
from pycanvas.latexform import (
    Form as Form,
)
from pycanvas.latexform import (
    Mark as Mark,
)
from pycanvas.latexform import (
    Spec as Spec,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["Box", "EMPTY", "Form", "Mark", "Spec"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.latexform")
