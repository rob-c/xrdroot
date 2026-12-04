"""What ``TSpectrum2Fit`` reports: every parameter's value and error, and each peak's volume.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import fit2result as _engine
from pyspectrum.fit2result import (
    PEAK as PEAK,
)
from pyspectrum.fit2result import (
    PI as PI,
)
from pyspectrum.fit2result import (
    SHARED2 as SHARED2,
)
from pyspectrum.fit2result import (
    FitResult as FitResult,
)
from pyspectrum.fit2result import (
    FitSettings2 as FitSettings2,
)
from pyspectrum.fit2result import (
    Fitted as Fitted,
)
from pyspectrum.fit2result import (
    Peak2Model as Peak2Model,
)
from pyspectrum.fit2result import (
    Peak2Setup as Peak2Setup,
)
from pyspectrum.fit2result import (
    _derivatives as _derivatives,
)
from pyspectrum.fit2result import (
    _found as _found,
)
from pyspectrum.fit2result import (
    _parts as _parts,
)
from pyspectrum.fit2result import (
    _reciprocal as _reciprocal,
)
from pyspectrum.fit2result import (
    _results as _results,
)
from pyspectrum.fit2result import (
    _root as _root,
)
from pyspectrum.fit2result import (
    _value_error as _value_error,
)
from pyspectrum.fit2result import (
    _volume_error as _volume_error,
)
from pyspectrum.fit2result import (
    _volumes as _volumes,
)
from pyspectrum.fit2result import (
    fit2 as fit2,
)
from pyspectrum.fit2result import (
    run as run,
)
from pyspectrum.fit2result import (
    volume as volume,
)

__all__ = [
    "FitResult",
    "FitSettings2",
    "Fitted",
    "PEAK",
    "PI",
    "Peak2Model",
    "Peak2Setup",
    "SHARED2",
    "fit2",
    "run",
    "volume",
]

import sys as _sys

_sys.modules[__name__] = _engine
