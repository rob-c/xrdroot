"""``TSpectrum::Unfolding``: a spectrum unfolded through a response matrix by Gold's method.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import unfolding as _engine
from pyspectrum.unfolding import (
    Array as Array,
)
from pyspectrum.unfolding import (
    _refusal as _refusal,
)
from pyspectrum.unfolding import (
    normalised as normalised,
)
from pyspectrum.unfolding import (
    ordered_sum as ordered_sum,
)
from pyspectrum.unfolding import (
    products as products,
)
from pyspectrum.unfolding import (
    unfold as unfold,
)

__all__ = [
    "Array",
    "normalised",
    "ordered_sum",
    "products",
    "unfold",
]

import sys as _sys

_sys.modules[__name__] = _engine
