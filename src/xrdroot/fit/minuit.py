"""Compatibility alias to standalone ``pyfit.fit.minuit``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.minuit import (
    STRATEGY as STRATEGY,
)
from pyfit.fit.minuit import (
    TOLERANCE as TOLERANCE,
)
from pyfit.fit.minuit import (
    _result as _result,
)
from pyfit.fit.minuit import (
    contour as contour,
)
from pyfit.fit.minuit import (
    core as core,
)
from pyfit.fit.minuit import (
    default_steps as default_steps,
)
from pyfit.fit.minuit import (
    iminuit as iminuit,
)
from pyfit.fit.minuit import (
    minimize as minimize,
)
from pyfit.fit.minuit import (
    minuit_messages as minuit_messages,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['contour', 'core', 'iminuit', 'minimize', 'minuit_messages']

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.minuit")
