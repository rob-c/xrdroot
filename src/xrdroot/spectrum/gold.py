"""``TSpectrum::Deconvolution``: Gold's deconvolution of a spectrum by a response, boosted.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import gold as _engine
from pyspectrum.gold import (
    FLOOR as FLOOR,
)
from pyspectrum.gold import (
    Array as Array,
)
from pyspectrum.gold import (
    Response as Response,
)
from pyspectrum.gold import (
    Symmetric as Symmetric,
)
from pyspectrum.gold import (
    correlate as correlate,
)
from pyspectrum.gold import (
    gather as gather,
)
from pyspectrum.gold import (
    gold as gold,
)
from pyspectrum.gold import (
    gold_step as gold_step,
)
from pyspectrum.gold import (
    ordered_sum as ordered_sum,
)
from pyspectrum.gold import (
    padded as padded,
)
from pyspectrum.gold import (
    response_of as response_of,
)

__all__ = [
    "Array",
    "FLOOR",
    "Response",
    "Symmetric",
    "correlate",
    "gather",
    "gold",
    "gold_step",
    "ordered_sum",
    "padded",
    "response_of",
]

import sys as _sys

_sys.modules[__name__] = _engine
