"""Compatibility alias to standalone ``pymultiplot.styles``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.styles import (
    ROOT_STYLE as ROOT_STYLE,
)
from pymultiplot.styles import (
    applied as applied,
)
from pymultiplot.styles import (
    dressed as dressed,
)
from pymultiplot.styles import (
    label as label,
)
from pymultiplot.styles import (
    use_style as use_style,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["ROOT_STYLE", "applied", "dressed", "label", "use_style"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.styles")
