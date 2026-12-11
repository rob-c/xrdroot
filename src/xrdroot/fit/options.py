"""Compatibility alias to standalone ``pyfit.fit.options``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.options import (
    FitOptions as FitOptions,
)
from pyfit.fit.options import (
    parse as parse,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['FitOptions', 'parse']

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.options")
