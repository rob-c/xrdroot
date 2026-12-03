"""``TSpectrum::SmoothMarkov``: a spectrum smoothed as the stationary state of a Markov chain.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import markov as _engine
from pyspectrum.markov import (
    Array as Array,
)
from pyspectrum.markov import (
    chain as chain,
)
from pyspectrum.markov import (
    markov_weights as markov_weights,
)
from pyspectrum.markov import (
    smooth_markov as smooth_markov,
)
from pyspectrum.markov import (
    step_weight as step_weight,
)

__all__ = [
    "Array",
    "chain",
    "markov_weights",
    "smooth_markov",
    "step_weight",
]

import sys as _sys

_sys.modules[__name__] = _engine
