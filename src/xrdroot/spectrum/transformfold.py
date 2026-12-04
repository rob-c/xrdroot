"""The folding around the mixed transforms: mirrored blocks, corrections, and reordering.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import transformfold as _engine
from pyspectrum.transformfold import (
    PI as PI,
)
from pyspectrum.transformfold import (
    SQRT2 as SQRT2,
)
from pyspectrum.transformfold import (
    WALSH_HAAR as WALSH_HAAR,
)
from pyspectrum.transformfold import (
    _blocks as _blocks,
)
from pyspectrum.transformfold import (
    _spacing as _spacing,
)
from pyspectrum.transformfold import (
    _to_front as _to_front,
)
from pyspectrum.transformfold import (
    _unfold as _unfold,
)
from pyspectrum.transformfold import (
    correct_cos as correct_cos,
)
from pyspectrum.transformfold import (
    correct_sin as correct_sin,
)
from pyspectrum.transformfold import (
    deal as deal,
)
from pyspectrum.transformfold import (
    gather as gather,
)
from pyspectrum.transformfold import (
    half_block as half_block,
)
from pyspectrum.transformfold import (
    load_mirrored as load_mirrored,
)
from pyspectrum.transformfold import (
    power2 as power2,
)
from pyspectrum.transformfold import (
    undeal as undeal,
)
from pyspectrum.transformfold import (
    unfold_cos as unfold_cos,
)
from pyspectrum.transformfold import (
    unfold_sin as unfold_sin,
)

__all__ = [
    "PI",
    "SQRT2",
    "WALSH_HAAR",
    "correct_cos",
    "correct_sin",
    "deal",
    "gather",
    "half_block",
    "load_mirrored",
    "power2",
    "undeal",
    "unfold_cos",
    "unfold_sin",
]

import sys as _sys

_sys.modules[__name__] = _engine
