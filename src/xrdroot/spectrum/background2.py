"""``TSpectrum2::Background``: the background under a two-dimensional spectrum, by clipping.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import background2 as _engine
from pyspectrum.background2 import (
    Array as Array,
)
from pyspectrum.background2 import (
    _around as _around,
)
from pyspectrum.background2 import (
    _raised as _raised,
)
from pyspectrum.background2 import (
    _refusal as _refusal,
)
from pyspectrum.background2 import (
    background2 as background2,
)
from pyspectrum.background2 import (
    clipped as clipped,
)
from pyspectrum.background2 import (
    one_step as one_step,
)
from pyspectrum.background2 import (
    successive as successive,
)

__all__ = [
    "Array",
    "background2",
    "clipped",
    "one_step",
    "successive",
]

import sys as _sys

_sys.modules[__name__] = _engine
