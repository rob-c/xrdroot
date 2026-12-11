"""The linear fitter: least squares solved exactly, for a function linear in its parameters.

The implementation lives in :mod:`pyminuit.minuit2.cost.linear`; this module re-exports its public
names and aliases itself to the engine module.
"""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyminuit.minuit2.cost.linear import (
    TOLERANCE as TOLERANCE,
)
from pyminuit.minuit2.cost.linear import (
    design as design,
)
from pyminuit.minuit2.cost.linear import (
    solve as solve,
)
from pyminuit.minuit2.cost.linear import (
    trimmed as trimmed,
)

__all__ = ["design", "solve", "trimmed"]

_sys.modules[__name__] = _importlib.import_module("pyminuit.minuit2.cost.linear")
