"""``TSpectrum2Transform``'s ``Transform``, ``FilterZonal`` and ``Enhance``, as ROOT does them.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transform2 as _engine
from pyspectrum.transform2 import (
    COS as COS,
)
from pyspectrum.transform2 import (
    FORWARD as FORWARD,
)
from pyspectrum.transform2 import (
    FOURIER as FOURIER,
)
from pyspectrum.transform2 import (
    FOURIER_MIXED as FOURIER_MIXED,
)
from pyspectrum.transform2 import (
    FOURIER_WALSH as FOURIER_WALSH,
)
from pyspectrum.transform2 import (
    INVERSE as INVERSE,
)
from pyspectrum.transform2 import (
    WALSH as WALSH,
)
from pyspectrum.transform2 import (
    Settings2 as Settings2,
)
from pyspectrum.transform2 import (
    _matrix as _matrix,
)
from pyspectrum.transform2 import (
    _modified as _modified,
)
from pyspectrum.transform2 import (
    _run as _run,
)
from pyspectrum.transform2 import (
    _sum as _sum,
)
from pyspectrum.transform2 import (
    dataclass as dataclass,
)
from pyspectrum.transform2 import (
    enhance2 as enhance2,
)
from pyspectrum.transform2 import (
    filter_zonal2 as filter_zonal2,
)
from pyspectrum.transform2 import (
    four_cos2 as four_cos2,
)
from pyspectrum.transform2 import (
    general2 as general2,
)
from pyspectrum.transform2 import (
    haar_walsh2 as haar_walsh2,
)
from pyspectrum.transform2 import (
    has_imaginary as has_imaginary,
)
from pyspectrum.transform2 import (
    transform2 as transform2,
)
from pyspectrum.transform2 import (
    workspace_length as workspace_length,
)

__all__ = [
    "COS",
    "FORWARD",
    "FOURIER",
    "FOURIER_MIXED",
    "FOURIER_WALSH",
    "INVERSE",
    "Settings2",
    "WALSH",
    "dataclass",
    "enhance2",
    "filter_zonal2",
    "four_cos2",
    "general2",
    "haar_walsh2",
    "has_imaginary",
    "transform2",
    "workspace_length",
]

import sys as _sys

_sys.modules[__name__] = _engine
