"""Compatibility alias to standalone ``pyfit.function.saved``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.saved import (
    interpolate as interpolate,
)
from pyfit.function.saved import (
    kept as kept,
)
from pyfit.function.saved import (
    sample as sample,
)
from pyfit.function.saved import (
    usable as usable,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['interpolate', 'kept', 'sample', 'usable']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.saved")
