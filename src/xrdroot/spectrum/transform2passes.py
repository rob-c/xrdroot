"""``TSpectrum2Transform``'s ``HaarWalsh2`` and ``FourCos2``: one transform along x, then y.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transform2passes as _engine
from pyspectrum.transform2passes import (
    COS as COS,
)
from pyspectrum.transform2passes import (
    FORWARD as FORWARD,
)
from pyspectrum.transform2passes import (
    FOURIER as FOURIER,
)
from pyspectrum.transform2passes import (
    HARTLEY as HARTLEY,
)
from pyspectrum.transform2passes import (
    INVERSE as INVERSE,
)
from pyspectrum.transform2passes import (
    SIN as SIN,
)
from pyspectrum.transform2passes import (
    _fourier_line as _fourier_line,
)
from pyspectrum.transform2passes import (
    _haar_walsh_line as _haar_walsh_line,
)
from pyspectrum.transform2passes import (
    _pass as _pass,
)
from pyspectrum.transform2passes import (
    cos_forward as cos_forward,
)
from pyspectrum.transform2passes import (
    cos_inverse as cos_inverse,
)
from pyspectrum.transform2passes import (
    forward as forward,
)
from pyspectrum.transform2passes import (
    four_cos2 as four_cos2,
)
from pyspectrum.transform2passes import (
    fourier as fourier,
)
from pyspectrum.transform2passes import (
    haar_walsh2 as haar_walsh2,
)
from pyspectrum.transform2passes import (
    imaginary_offset as imaginary_offset,
)
from pyspectrum.transform2passes import (
    inverse as inverse,
)
from pyspectrum.transform2passes import (
    sin_forward as sin_forward,
)
from pyspectrum.transform2passes import (
    sin_inverse as sin_inverse,
)

__all__ = [
    "COS",
    "FORWARD",
    "FOURIER",
    "HARTLEY",
    "INVERSE",
    "SIN",
    "cos_forward",
    "cos_inverse",
    "forward",
    "four_cos2",
    "fourier",
    "haar_walsh2",
    "imaginary_offset",
    "inverse",
    "sin_forward",
    "sin_inverse",
]

import sys as _sys

_sys.modules[__name__] = _engine
