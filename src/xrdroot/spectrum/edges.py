"""Compton edges: the steps SNIP clips through, put back in the spectrum's own shape.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import edges as _engine
from pyspectrum.edges import (
    Array as Array,
)
from pyspectrum.edges import (
    _excess as _excess,
)
from pyspectrum.edges import (
    _gap_end as _gap_end,
)
from pyspectrum.edges import (
    _redraw as _redraw,
)
from pyspectrum.edges import (
    compton_edges as compton_edges,
)

__all__ = [
    "Array",
    "compton_edges",
]

import sys as _sys

_sys.modules[__name__] = _engine
