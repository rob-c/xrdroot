"""``TSpectrum2Fit``: 2-D peaks, each with a ridge in x and in y, fitted to a spectrum.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import fit2 as _engine
from pyspectrum.fit2 import (
    _DERIVATIVES2 as _DERIVATIVES2,
)
from pyspectrum.fit2 import (
    _HOLDS2 as _HOLDS2,
)
from pyspectrum.fit2 import (
    _SECONDS as _SECONDS,
)
from pyspectrum.fit2 import (
    PEAK as PEAK,
)
from pyspectrum.fit2 import (
    SHARED2 as SHARED2,
)
from pyspectrum.fit2 import (
    START2 as START2,
)
from pyspectrum.fit2 import (
    FitSettings as FitSettings,
)
from pyspectrum.fit2 import (
    FitSettings2 as FitSettings2,
)
from pyspectrum.fit2 import (
    Peak2Model as Peak2Model,
)
from pyspectrum.fit2 import (
    Peak2Setup as Peak2Setup,
)
from pyspectrum.fit2 import (
    _at_least as _at_least,
)
from pyspectrum.fit2 import (
    _free as _free,
)
from pyspectrum.fit2 import (
    _held as _held,
)
from pyspectrum.fit2 import (
    _pick as _pick,
)
from pyspectrum.fit2 import (
    _ridge_amp as _ridge_amp,
)
from pyspectrum.fit2 import (
    _ridge_pos as _ridge_pos,
)
from pyspectrum.fit2 import (
    _ridge_pos2 as _ridge_pos2,
)
from pyspectrum.fit2 import (
    _ridge_step as _ridge_step,
)
from pyspectrum.fit2 import (
    _ridge_tail as _ridge_tail,
)
from pyspectrum.fit2 import (
    _slope_held as _slope_held,
)
from pyspectrum.fit2 import (
    _whole as _whole,
)
from pyspectrum.fit2 import (
    dataclass as dataclass,
)
from pyspectrum.fit2 import (
    field as field,
)

__all__ = [
    "FitSettings",
    "FitSettings2",
    "PEAK",
    "Peak2Model",
    "Peak2Setup",
    "SHARED2",
    "START2",
    "dataclass",
    "field",
]

import sys as _sys

_sys.modules[__name__] = _engine
