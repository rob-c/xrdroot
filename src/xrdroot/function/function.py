"""Compatibility alias to standalone ``pyfit.function.function``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.function import (
    FUNCTIONS as FUNCTIONS,
)
from pyfit.function.function import (
    Function as Function,
)
from pyfit.function.function import (
    _numerically as _numerically,
)
from pyfit.function.function import (
    dress as dress,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['FUNCTIONS', 'Function']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.function")
