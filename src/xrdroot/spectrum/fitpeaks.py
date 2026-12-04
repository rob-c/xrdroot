"""The peak ``TSpectrumFit`` fits, and its derivatives, over every channel at once.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import fitpeaks as _engine
from pyspectrum.fitpeaks import (
    DA1 as DA1,
)
from pyspectrum.fitpeaks import (
    DA2 as DA2,
)
from pyspectrum.fitpeaks import (
    DA3 as DA3,
)
from pyspectrum.fitpeaks import (
    DAP as DAP,
)
from pyspectrum.fitpeaks import (
    EXP_LIMIT as EXP_LIMIT,
)
from pyspectrum.fitpeaks import (
    ODM_PI as ODM_PI,
)
from pyspectrum.fitpeaks import (
    _added as _added,
)
from pyspectrum.fitpeaks import (
    _c_div as _c_div,
)
from pyspectrum.fitpeaks import (
    _column as _column,
)
from pyspectrum.fitpeaks import (
    _exp_below as _exp_below,
)
from pyspectrum.fitpeaks import (
    _gauss as _gauss,
)
from pyspectrum.fitpeaks import (
    _near as _near,
)
from pyspectrum.fitpeaks import (
    _offsets as _offsets,
)
from pyspectrum.fitpeaks import (
    _tail_area as _tail_area,
)
from pyspectrum.fitpeaks import (
    _tail_exp as _tail_exp,
)
from pyspectrum.fitpeaks import (
    _tails as _tails,
)
from pyspectrum.fitpeaks import (
    area as area,
)
from pyspectrum.fitpeaks import (
    deramp as deramp,
)
from pyspectrum.fitpeaks import (
    derb as derb,
)
from pyspectrum.fitpeaks import (
    derderi0 as derderi0,
)
from pyspectrum.fitpeaks import (
    derdersigma as derdersigma,
)
from pyspectrum.fitpeaks import (
    derfc as derfc,
)
from pyspectrum.fitpeaks import (
    deri0 as deri0,
)
from pyspectrum.fitpeaks import (
    derpa as derpa,
)
from pyspectrum.fitpeaks import (
    ders as ders,
)
from pyspectrum.fitpeaks import (
    dersigma as dersigma,
)
from pyspectrum.fitpeaks import (
    dert as dert,
)
from pyspectrum.fitpeaks import (
    erfc as erfc,
)
from pyspectrum.fitpeaks import (
    ourpowl as ourpowl,
)
from pyspectrum.fitpeaks import (
    peaksum as peaksum,
)
from pyspectrum.fitpeaks import (
    shape as shape,
)

__all__ = [
    "DA1",
    "DA2",
    "DA3",
    "DAP",
    "EXP_LIMIT",
    "ODM_PI",
    "area",
    "deramp",
    "derb",
    "derderi0",
    "derdersigma",
    "derfc",
    "deri0",
    "derpa",
    "ders",
    "dersigma",
    "dert",
    "erfc",
    "ourpowl",
    "peaksum",
    "shape",
]

import sys as _sys

_sys.modules[__name__] = _engine
