"""The peaks ``TSpectrum2Fit`` fits, and their derivatives, over every channel at once.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import fit2peaks as _engine
from pyspectrum.fit2peaks import (
    EXP_LIMIT as EXP_LIMIT,
)
from pyspectrum.fit2peaks import (
    PI as PI,
)
from pyspectrum.fit2peaks import (
    S2 as S2,
)
from pyspectrum.fit2peaks import (
    Peaks2 as Peaks2,
)
from pyspectrum.fit2peaks import (
    _below as _below,
)
from pyspectrum.fit2peaks import (
    _exp as _exp,
)
from pyspectrum.fit2peaks import (
    _moved2 as _moved2,
)
from pyspectrum.fit2peaks import (
    _moved_step as _moved_step,
)
from pyspectrum.fit2peaks import (
    _moved_tail as _moved_tail,
)
from pyspectrum.fit2peaks import (
    _sloped as _sloped,
)
from pyspectrum.fit2peaks import (
    column as column,
)
from pyspectrum.fit2peaks import (
    deramp2 as deramp2,
)
from pyspectrum.fit2peaks import (
    derampx as derampx,
)
from pyspectrum.fit2peaks import (
    derderi01 as derderi01,
)
from pyspectrum.fit2peaks import (
    derderi02 as derderi02,
)
from pyspectrum.fit2peaks import (
    derfc as derfc,
)
from pyspectrum.fit2peaks import (
    deri01 as deri01,
)
from pyspectrum.fit2peaks import (
    deri02 as deri02,
)
from pyspectrum.fit2peaks import (
    erfc as erfc,
)
from pyspectrum.fit2peaks import (
    gauss2 as gauss2,
)
from pyspectrum.fit2peaks import (
    near as near,
)
from pyspectrum.fit2peaks import (
    offsets as offsets,
)
from pyspectrum.fit2peaks import (
    pair as pair,
)
from pyspectrum.fit2peaks import (
    peaksum as peaksum,
)
from pyspectrum.fit2peaks import (
    plain as plain,
)
from pyspectrum.fit2peaks import (
    ridge as ridge,
)
from pyspectrum.fit2peaks import (
    shape2 as shape2,
)
from pyspectrum.fit2peaks import (
    tailed as tailed,
)
from pyspectrum.fit2peaks import (
    term2 as term2,
)
from pyspectrum.fit2peaks import (
    txy_term as txy_term,
)
from pyspectrum.fit2peaks import (
    within as within,
)

__all__ = [
    "EXP_LIMIT",
    "PI",
    "Peaks2",
    "S2",
    "column",
    "deramp2",
    "derampx",
    "derderi01",
    "derderi02",
    "derfc",
    "deri01",
    "deri02",
    "erfc",
    "gauss2",
    "near",
    "offsets",
    "pair",
    "peaksum",
    "plain",
    "ridge",
    "shape2",
    "tailed",
    "term2",
    "txy_term",
    "within",
]

import sys as _sys

_sys.modules[__name__] = _engine
