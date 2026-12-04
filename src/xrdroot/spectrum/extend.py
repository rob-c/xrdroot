"""The spectrum ``TSpectrum::SearchHighRes`` works on: extended, cleared of background, smoothed.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import extend as _engine
from pyspectrum.extend import (
    SMOOTHING_HALF as SMOOTHING_HALF,
)
from pyspectrum.extend import (
    Array as Array,
)
from pyspectrum.extend import (
    _clipped as _clipped,
)
from pyspectrum.extend import (
    cleared as cleared,
)
from pyspectrum.extend import (
    clip_pass as clip_pass,
)
from pyspectrum.extend import (
    extended as extended,
)
from pyspectrum.extend import (
    left_slope as left_slope,
)
from pyspectrum.extend import (
    smooth_markov as smooth_markov,
)

__all__ = [
    "Array",
    "SMOOTHING_HALF",
    "cleared",
    "clip_pass",
    "extended",
    "left_slope",
    "smooth_markov",
]

import sys as _sys

_sys.modules[__name__] = _engine
