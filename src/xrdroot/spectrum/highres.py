"""The deconvolution inside ``TSpectrum::SearchHighRes``: by a Gaussian of the peaks' sigma.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import highres as _engine
from pyspectrum.highres import (
    FLOOR as FLOOR,
)
from pyspectrum.highres import (
    Array as Array,
)
from pyspectrum.highres import (
    Deconvolved as Deconvolved,
)
from pyspectrum.highres import (
    Response as Response,
)
from pyspectrum.highres import (
    deconvolved as deconvolved,
)
from pyspectrum.highres import (
    gather as gather,
)
from pyspectrum.highres import (
    gaussian_response as gaussian_response,
)
from pyspectrum.highres import (
    ordered_sum as ordered_sum,
)
from pyspectrum.highres import (
    padded as padded,
)

__all__ = [
    "Array",
    "Deconvolved",
    "FLOOR",
    "Response",
    "deconvolved",
    "gather",
    "gaussian_response",
    "ordered_sum",
    "padded",
]

import sys as _sys

_sys.modules[__name__] = _engine
