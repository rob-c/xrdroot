"""Compatibility alias to standalone ``pyfit.function.ndtri``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.ndtri import (
    ndtri as ndtri,
)
from pyfit.function.ndtri import (
    normal_cdf_c as normal_cdf_c,
)
from pyfit.function.ndtri import (
    normal_quantile_c as normal_quantile_c,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['ndtri', 'normal_cdf_c', 'normal_quantile_c']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.ndtri")
