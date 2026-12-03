"""``TSpectrum::DeconvolutionRL``: Richardson and Lucy's deconvolution, boosted.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import lucy as _engine
from pyspectrum.lucy import (
    Array as Array,
)
from pyspectrum.lucy import (
    LucyStep as LucyStep,
)
from pyspectrum.lucy import (
    Response as Response,
)
from pyspectrum.lucy import (
    gather as gather,
)
from pyspectrum.lucy import (
    lucy as lucy,
)
from pyspectrum.lucy import (
    ordered_sum as ordered_sum,
)
from pyspectrum.lucy import (
    padded as padded,
)

__all__ = [
    "Array",
    "LucyStep",
    "Response",
    "gather",
    "lucy",
    "ordered_sum",
    "padded",
]

import sys as _sys

_sys.modules[__name__] = _engine
