"""Compatibility alias to standalone ``pyfit.function.library``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.library import (
    CALLS as CALLS,
)
from pyfit.function.library import (
    CAST_CALLS as CAST_CALLS,
)
from pyfit.function.library import (
    CONSTANTS as CONSTANTS,
)
from pyfit.function.library import (
    PHYSICAL as PHYSICAL,
)
from pyfit.function.library import (
    Call as Call,
)
from pyfit.function.library import (
    register_extra as register_extra,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['CALLS', 'CAST_CALLS', 'CONSTANTS', 'Call', 'PHYSICAL', 'register_extra']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.library")
