"""Compatibility alias to standalone ``pyfit.fit.defaults``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.defaults import (
    DEFAULTS as DEFAULTS,
)
from pyfit.fit.defaults import (
    default as default,
)
from pyfit.fit.defaults import (
    minimizer_algo as minimizer_algo,
)
from pyfit.fit.defaults import (
    minimizer_type as minimizer_type,
)
from pyfit.fit.defaults import (
    set_minimizer as set_minimizer,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['DEFAULTS', 'default', 'minimizer_algo', 'minimizer_type', 'set_minimizer']

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.defaults")
