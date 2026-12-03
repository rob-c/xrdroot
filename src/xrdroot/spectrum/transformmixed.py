"""The mixed transforms' butterflies: ``GeneralExe``, ``GeneralInv`` and ``BitReverseHaar``.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transformmixed as _engine
from pyspectrum.transformmixed import (
    HAAR_MIXED as HAAR_MIXED,
)
from pyspectrum.transformmixed import (
    HALF_SQRT2 as HALF_SQRT2,
)
from pyspectrum.transformmixed import (
    PI as PI,
)
from pyspectrum.transformmixed import (
    WALSH_HAAR as WALSH_HAAR,
)
from pyspectrum.transformmixed import (
    _copy_back as _copy_back,
)
from pyspectrum.transformmixed import (
    _exe_fly as _exe_fly,
)
from pyspectrum.transformmixed import (
    _inv_fly as _inv_fly,
)
from pyspectrum.transformmixed import (
    _pairs as _pairs,
)
from pyspectrum.transformmixed import (
    _stage as _stage,
)
from pyspectrum.transformmixed import (
    _twiddles as _twiddles,
)
from pyspectrum.transformmixed import (
    bit_reverse_haar as bit_reverse_haar,
)
from pyspectrum.transformmixed import (
    bit_reversed as bit_reversed,
)
from pyspectrum.transformmixed import (
    general_exe as general_exe,
)
from pyspectrum.transformmixed import (
    general_inv as general_inv,
)
from pyspectrum.transformmixed import (
    stages as stages,
)

__all__ = [
    "HAAR_MIXED",
    "HALF_SQRT2",
    "PI",
    "WALSH_HAAR",
    "bit_reverse_haar",
    "bit_reversed",
    "general_exe",
    "general_inv",
    "stages",
]

import sys as _sys

_sys.modules[__name__] = _engine
