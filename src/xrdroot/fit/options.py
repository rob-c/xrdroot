"""Fit option parsing (ROOT's fit option letters).

The implementation lives in :mod:`pyminuit.minuit2.cost.options`; this module re-exports its public
names and aliases itself to the engine module.
"""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyminuit.minuit2.cost.options import (
    FitOptions as FitOptions,
)
from pyminuit.minuit2.cost.options import (
    parse as parse,
)

__all__ = ["FitOptions", "parse"]

_sys.modules[__name__] = _importlib.import_module("pyminuit.minuit2.cost.options")
