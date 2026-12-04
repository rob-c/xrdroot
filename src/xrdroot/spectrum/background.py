"""``TSpectrum::Background``: the background under a spectrum's peaks, by SNIP clipping.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import background as _engine
from pyspectrum.background import (
    FILTER_ORDERS as FILTER_ORDERS,
)
from pyspectrum.background import (
    WINDOWS as WINDOWS,
)
from pyspectrum.background import (
    Array as Array,
)
from pyspectrum.background import (
    _estimate as _estimate,
)
from pyspectrum.background import (
    _refusal as _refusal,
)
from pyspectrum.background import (
    background as background,
)
from pyspectrum.background import (
    clip_pass as clip_pass,
)
from pyspectrum.background import (
    combination as combination,
)
from pyspectrum.background import (
    compton_edges as compton_edges,
)
from pyspectrum.background import (
    shifted_mean as shifted_mean,
)
from pyspectrum.background import (
    terms as terms,
)

__all__ = [
    "Array",
    "FILTER_ORDERS",
    "WINDOWS",
    "background",
    "clip_pass",
    "combination",
    "compton_edges",
    "shifted_mean",
    "terms",
]

import sys as _sys

_sys.modules[__name__] = _engine
