"""``TSpectrumFit``: peaks of one common sigma fitted to a spectrum's channels.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import fit as _engine
from pyspectrum.fit import (
    _DERIVATIVES as _DERIVATIVES,
)
from pyspectrum.fit import (
    _HOLDS as _HOLDS,
)
from pyspectrum.fit import (
    SHARED as SHARED,
)
from pyspectrum.fit import (
    START as START,
)
from pyspectrum.fit import (
    FitResult as FitResult,
)
from pyspectrum.fit import (
    FitSettings as FitSettings,
)
from pyspectrum.fit import (
    Fitted as Fitted,
)
from pyspectrum.fit import (
    PeakModel as PeakModel,
)
from pyspectrum.fit import (
    PeakSetup as PeakSetup,
)
from pyspectrum.fit import (
    _area_error as _area_error,
)
from pyspectrum.fit import (
    _areas as _areas,
)
from pyspectrum.fit import (
    _by_amplitude as _by_amplitude,
)
from pyspectrum.fit import (
    _by_b as _by_b,
)
from pyspectrum.fit import (
    _by_position as _by_position,
)
from pyspectrum.fit import (
    _by_s as _by_s,
)
from pyspectrum.fit import (
    _by_sigma as _by_sigma,
)
from pyspectrum.fit import (
    _by_t as _by_t,
)
from pyspectrum.fit import (
    _error as _error,
)
from pyspectrum.fit import (
    _found as _found,
)
from pyspectrum.fit import (
    _free as _free,
)
from pyspectrum.fit import (
    _held as _held,
)
from pyspectrum.fit import (
    _parts as _parts,
)
from pyspectrum.fit import (
    _pick as _pick,
)
from pyspectrum.fit import (
    _results as _results,
)
from pyspectrum.fit import (
    _slope_held as _slope_held,
)
from pyspectrum.fit import (
    _value_error as _value_error,
)
from pyspectrum.fit import (
    dataclass as dataclass,
)
from pyspectrum.fit import (
    field as field,
)
from pyspectrum.fit import (
    fit as fit,
)
from pyspectrum.fit import (
    run as run,
)

__all__ = [
    "FitResult",
    "FitSettings",
    "Fitted",
    "PeakModel",
    "PeakSetup",
    "SHARED",
    "START",
    "dataclass",
    "field",
    "fit",
    "run",
]

import sys as _sys

_sys.modules[__name__] = _engine
