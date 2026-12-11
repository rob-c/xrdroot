"""Compatibility alias to standalone ``pyfit.function.analytic``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.analytic import (
    erf as erf,
)
from pyfit.function.analytic import (
    erfc as erfc,
)
from pyfit.function.analytic import (
    gaussian_cdf as gaussian_cdf,
)
from pyfit.function.analytic import (
    integral as integral,
)
from pyfit.function.analytic import (
    landau_cdf as landau_cdf,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['erf', 'erfc', 'gaussian_cdf', 'integral', 'landau_cdf']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.analytic")
