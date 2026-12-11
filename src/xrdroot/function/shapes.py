"""Compatibility alias to standalone ``pyfit.function.shapes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.shapes import (
    Expanded as Expanded,
)
from pyfit.function.shapes import (
    expand as expand,
)
from pyfit.function.shapes import (
    param_order as param_order,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['Expanded', 'expand', 'param_order']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.shapes")
