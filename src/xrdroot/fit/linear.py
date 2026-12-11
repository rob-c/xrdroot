"""Compatibility alias to standalone ``pyfit.fit.linear``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.linear import (
    design as design,
)
from pyfit.fit.linear import (
    solve as solve,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['design', 'solve']

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.linear")
