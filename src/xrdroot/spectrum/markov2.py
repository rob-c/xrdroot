"""``TSpectrum2::SmoothMarkov``: a two-dimensional spectrum smoothed by a Markov chain.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import markov2 as _engine
from pyspectrum.markov2 import (
    Array as Array,
)
from pyspectrum.markov2 import (
    _edge as _edge,
)
from pyspectrum.markov2 import (
    _inner_weights as _inner_weights,
)
from pyspectrum.markov2 import (
    chain2 as chain2,
)
from pyspectrum.markov2 import (
    markov_weights as markov_weights,
)
from pyspectrum.markov2 import (
    smooth_markov2 as smooth_markov2,
)
from pyspectrum.markov2 import (
    step_weight as step_weight,
)

__all__ = [
    "Array",
    "chain2",
    "markov_weights",
    "smooth_markov2",
    "step_weight",
]

import sys as _sys

_sys.modules[__name__] = _engine
