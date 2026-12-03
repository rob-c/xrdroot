"""``TSpectrum2::Deconvolution``: Gold's deconvolution in two dimensions, boosted.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import gold2 as _engine
from pyspectrum.gold2 import (
    Array as Array,
)
from pyspectrum.gold2 import (
    Response2 as Response2,
)
from pyspectrum.gold2 import (
    autocorrelation as autocorrelation,
)
from pyspectrum.gold2 import (
    correlated as correlated,
)
from pyspectrum.gold2 import (
    gold2 as gold2,
)
from pyspectrum.gold2 import (
    gold2_step as gold2_step,
)

__all__ = [
    "Array",
    "Response2",
    "autocorrelation",
    "correlated",
    "gold2",
    "gold2_step",
]

import sys as _sys

_sys.modules[__name__] = _engine
