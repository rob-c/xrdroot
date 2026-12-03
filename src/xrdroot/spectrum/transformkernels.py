"""The fast transforms themselves - Haar, Walsh, Fourier - on ROOT's working space.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transformkernels as _engine
from pyspectrum.transformkernels import (
    FORWARD as FORWARD,
)
from pyspectrum.transformkernels import (
    INVERSE as INVERSE,
)
from pyspectrum.transformkernels import (
    PI as PI,
)
from pyspectrum.transformkernels import (
    _fourier_scale as _fourier_scale,
)
from pyspectrum.transformkernels import (
    _fourier_stage as _fourier_stage,
)
from pyspectrum.transformkernels import (
    _haar_forward as _haar_forward,
)
from pyspectrum.transformkernels import (
    _haar_inverse as _haar_inverse,
)
from pyspectrum.transformkernels import (
    _haar_scale as _haar_scale,
)
from pyspectrum.transformkernels import (
    bit_reverse as bit_reverse,
)
from pyspectrum.transformkernels import (
    bit_reversed as bit_reversed,
)
from pyspectrum.transformkernels import (
    fourier as fourier,
)
from pyspectrum.transformkernels import (
    haar as haar,
)
from pyspectrum.transformkernels import (
    stages as stages,
)
from pyspectrum.transformkernels import (
    walsh as walsh,
)

__all__ = [
    "FORWARD",
    "INVERSE",
    "PI",
    "bit_reverse",
    "bit_reversed",
    "fourier",
    "haar",
    "stages",
    "walsh",
]

import sys as _sys

_sys.modules[__name__] = _engine
