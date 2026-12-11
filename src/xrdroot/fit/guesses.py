"""Automatic starting-value estimators for standard fit shapes.

The implementation lives in :mod:`pyminuit.minuit2.cost.guesses`; this module re-exports its public
names and aliases itself to the engine module.
"""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyminuit.minuit2.cost.guesses import (
    init_2d_gaus as init_2d_gaus,
)
from pyminuit.minuit2.cost.guesses import (
    init_expo as init_expo,
)
from pyminuit.minuit2.cost.guesses import (
    init_gaus as init_gaus,
)
from pyminuit.minuit2.cost.guesses import (
    initial as initial,
)
from pyminuit.minuit2.cost.guesses import (
    peak_seed_2d as peak_seed_2d,
)

__all__ = ["init_gaus", "init_2d_gaus", "init_expo", "initial", "peak_seed_2d"]

_sys.modules[__name__] = _importlib.import_module("pyminuit.minuit2.cost.guesses")
