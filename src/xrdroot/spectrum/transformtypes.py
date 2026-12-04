"""The kinds of transform ``TSpectrumTransform`` knows, by ROOT's numbers.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transformtypes as _engine
from pyspectrum.transformtypes import (
    COS as COS,
)
from pyspectrum.transformtypes import (
    COS_HAAR as COS_HAAR,
)
from pyspectrum.transformtypes import (
    COS_MIXED as COS_MIXED,
)
from pyspectrum.transformtypes import (
    COS_WALSH as COS_WALSH,
)
from pyspectrum.transformtypes import (
    FORWARD as FORWARD,
)
from pyspectrum.transformtypes import (
    FOURIER as FOURIER,
)
from pyspectrum.transformtypes import (
    FOURIER_HAAR as FOURIER_HAAR,
)
from pyspectrum.transformtypes import (
    FOURIER_MIXED as FOURIER_MIXED,
)
from pyspectrum.transformtypes import (
    FOURIER_WALSH as FOURIER_WALSH,
)
from pyspectrum.transformtypes import (
    HAAR as HAAR,
)
from pyspectrum.transformtypes import (
    HAAR_MIXED as HAAR_MIXED,
)
from pyspectrum.transformtypes import (
    HALF_SQRT2 as HALF_SQRT2,
)
from pyspectrum.transformtypes import (
    HARTLEY as HARTLEY,
)
from pyspectrum.transformtypes import (
    INVERSE as INVERSE,
)
from pyspectrum.transformtypes import (
    PI as PI,
)
from pyspectrum.transformtypes import (
    PLAIN_MIXED as PLAIN_MIXED,
)
from pyspectrum.transformtypes import (
    SIN as SIN,
)
from pyspectrum.transformtypes import (
    SIN_HAAR as SIN_HAAR,
)
from pyspectrum.transformtypes import (
    SIN_MIXED as SIN_MIXED,
)
from pyspectrum.transformtypes import (
    SIN_WALSH as SIN_WALSH,
)
from pyspectrum.transformtypes import (
    SQRT2 as SQRT2,
)
from pyspectrum.transformtypes import (
    WALSH as WALSH,
)
from pyspectrum.transformtypes import (
    WALSH_HAAR as WALSH_HAAR,
)
from pyspectrum.transformtypes import (
    power2 as power2,
)
from pyspectrum.transformtypes import (
    stages as stages,
)

__all__ = [
    "COS",
    "COS_HAAR",
    "COS_MIXED",
    "COS_WALSH",
    "FORWARD",
    "FOURIER",
    "FOURIER_HAAR",
    "FOURIER_MIXED",
    "FOURIER_WALSH",
    "HAAR",
    "HAAR_MIXED",
    "HALF_SQRT2",
    "HARTLEY",
    "INVERSE",
    "PI",
    "PLAIN_MIXED",
    "SIN",
    "SIN_HAAR",
    "SIN_MIXED",
    "SIN_WALSH",
    "SQRT2",
    "WALSH",
    "WALSH_HAAR",
    "power2",
    "stages",
]

import sys as _sys

_sys.modules[__name__] = _engine
