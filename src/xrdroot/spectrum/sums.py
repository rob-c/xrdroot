"""Sums of products added term by term, as ROOT's inner loops add them, for every output at once.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import sums as _engine
from pyspectrum.sums import (
    Array as Array,
)
from pyspectrum.sums import (
    gather as gather,
)
from pyspectrum.sums import (
    ordered_sum as ordered_sum,
)
from pyspectrum.sums import (
    padded as padded,
)

__all__ = [
    "Array",
    "gather",
    "ordered_sum",
    "padded",
]

import sys as _sys

_sys.modules[__name__] = _engine
