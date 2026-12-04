"""The sums SNIP clipping is made of, element by element in ROOT's order, over whole arrays.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import clipping as _engine
from pyspectrum.clipping import (
    ORDERS as ORDERS,
)
from pyspectrum.clipping import (
    SMOOTHED_EIGHTH as SMOOTHED_EIGHTH,
)
from pyspectrum.clipping import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyspectrum.clipping import (
    Array as Array,
)
from pyspectrum.clipping import (
    combination as combination,
)
from pyspectrum.clipping import (
    shifted_mean as shifted_mean,
)
from pyspectrum.clipping import (
    terms as terms,
)

__all__ = [
    "Array",
    "ORDERS",
    "SMOOTHED_EIGHTH",
    "TYPE_CHECKING",
    "combination",
    "shifted_mean",
    "terms",
]

import sys as _sys

_sys.modules[__name__] = _engine
