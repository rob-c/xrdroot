"""``TSpectrum2::SearchHighRes``: peaks found in a plane sharpened by deconvolution.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import search2 as _engine
from pyspectrum.search2 import (
    FLOOR as FLOOR,
)
from pyspectrum.search2 import (
    THRESHOLD as THRESHOLD,
)
from pyspectrum.search2 import (
    WIDEST as WIDEST,
)
from pyspectrum.search2 import (
    Array as Array,
)
from pyspectrum.search2 import (
    Found as Found,
)
from pyspectrum.search2 import (
    Response2 as Response2,
)
from pyspectrum.search2 import (
    _centroid as _centroid,
)
from pyspectrum.search2 import (
    _insert2 as _insert2,
)
from pyspectrum.search2 import (
    _maxima as _maxima,
)
from pyspectrum.search2 import (
    _refusal as _refusal,
)
from pyspectrum.search2 import (
    autocorrelation as autocorrelation,
)
from pyspectrum.search2 import (
    cleared2 as cleared2,
)
from pyspectrum.search2 import (
    correlated as correlated,
)
from pyspectrum.search2 import (
    deconvolved2 as deconvolved2,
)
from pyspectrum.search2 import (
    gaussian_plane as gaussian_plane,
)
from pyspectrum.search2 import (
    search_high_res2 as search_high_res2,
)

__all__ = [
    "Array",
    "FLOOR",
    "Found",
    "Response2",
    "THRESHOLD",
    "WIDEST",
    "autocorrelation",
    "cleared2",
    "correlated",
    "deconvolved2",
    "gaussian_plane",
    "search_high_res2",
]

import sys as _sys

_sys.modules[__name__] = _engine
