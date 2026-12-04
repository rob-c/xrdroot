"""``TSpectrum::SearchHighRes``: peaks found in a spectrum sharpened by deconvolution.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import search as _engine
from pyspectrum.search import (
    THRESHOLD as THRESHOLD,
)
from pyspectrum.search import (
    WIDEST as WIDEST,
)
from pyspectrum.search import (
    Array as Array,
)
from pyspectrum.search import (
    Found as Found,
)
from pyspectrum.search import (
    _candidates as _candidates,
)
from pyspectrum.search import (
    _centroid as _centroid,
)
from pyspectrum.search import (
    _insert as _insert,
)
from pyspectrum.search import (
    _refusal as _refusal,
)
from pyspectrum.search import (
    cleared as cleared,
)
from pyspectrum.search import (
    dataclass as dataclass,
)
from pyspectrum.search import (
    deconvolved as deconvolved,
)
from pyspectrum.search import (
    extended as extended,
)
from pyspectrum.search import (
    field as field,
)
from pyspectrum.search import (
    left_slope as left_slope,
)
from pyspectrum.search import (
    search_high_res as search_high_res,
)

__all__ = [
    "Array",
    "Found",
    "THRESHOLD",
    "WIDEST",
    "cleared",
    "dataclass",
    "deconvolved",
    "extended",
    "field",
    "left_slope",
    "search_high_res",
]

import sys as _sys

_sys.modules[__name__] = _engine
