"""The plane ``TSpectrum2::SearchHighRes`` works on: extended, cleared, smoothed - ROOT's way.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import prepare2 as _engine
from pyspectrum.prepare2 import (
    REGIONS as REGIONS,
)
from pyspectrum.prepare2 import (
    Array as Array,
)
from pyspectrum.prepare2 import (
    _background as _background,
)
from pyspectrum.prepare2 import (
    cleared2 as cleared2,
)
from pyspectrum.prepare2 import (
    clipped as clipped,
)
from pyspectrum.prepare2 import (
    smooth_markov2 as smooth_markov2,
)
from pyspectrum.prepare2 import (
    successive as successive,
)
from pyspectrum.prepare2 import (
    through_rows as through_rows,
)

__all__ = [
    "Array",
    "REGIONS",
    "cleared2",
    "clipped",
    "smooth_markov2",
    "successive",
    "through_rows",
]

import sys as _sys

_sys.modules[__name__] = _engine
