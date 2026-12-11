"""Compatibility alias to standalone ``pyfit.function.mathsformula``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.mathsformula import (
    _arity as _arity,
)
from pyfit.function.mathsformula import (
    _functions as _functions,
)
from pyfit.function.mathsformula import (
    _vectorised as _vectorised,
)
from pyfit.function.mathsformula import (
    register as register,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = []

_sys.modules[__name__] = _importlib.import_module("pyfit.function.mathsformula")
