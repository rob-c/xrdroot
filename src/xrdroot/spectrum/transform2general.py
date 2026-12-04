"""``TSpectrum2Transform::General2``: a mixed transform of every column, then every row.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transform2general as _engine
from pyspectrum.transform2general import (
    COS_MIXED as COS_MIXED,
)
from pyspectrum.transform2general import (
    FORWARD as FORWARD,
)
from pyspectrum.transform2general import (
    PLAIN_MIXED as PLAIN_MIXED,
)
from pyspectrum.transform2general import (
    _forward_line as _forward_line,
)
from pyspectrum.transform2general import (
    _imag as _imag,
)
from pyspectrum.transform2general import (
    _inverse_line as _inverse_line,
)
from pyspectrum.transform2general import (
    bit_reverse_haar as bit_reverse_haar,
)
from pyspectrum.transform2general import (
    correct_cos as correct_cos,
)
from pyspectrum.transform2general import (
    correct_sin as correct_sin,
)
from pyspectrum.transform2general import (
    deal as deal,
)
from pyspectrum.transform2general import (
    gather as gather,
)
from pyspectrum.transform2general import (
    general2 as general2,
)
from pyspectrum.transform2general import (
    general_exe as general_exe,
)
from pyspectrum.transform2general import (
    general_inv as general_inv,
)
from pyspectrum.transform2general import (
    load_mirrored as load_mirrored,
)
from pyspectrum.transform2general import (
    power2 as power2,
)
from pyspectrum.transform2general import (
    undeal as undeal,
)
from pyspectrum.transform2general import (
    unfold_cos as unfold_cos,
)
from pyspectrum.transform2general import (
    unfold_sin as unfold_sin,
)

__all__ = [
    "COS_MIXED",
    "FORWARD",
    "PLAIN_MIXED",
    "bit_reverse_haar",
    "correct_cos",
    "correct_sin",
    "deal",
    "gather",
    "general2",
    "general_exe",
    "general_inv",
    "load_mirrored",
    "power2",
    "undeal",
    "unfold_cos",
    "unfold_sin",
]

import sys as _sys

_sys.modules[__name__] = _engine
