"""``TSpectrum2Fit``'s derivatives by the parameters its peaks share.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import fit2ders as _engine
from pyspectrum.fit2ders import (
    S2 as S2,
)
from pyspectrum.fit2ders import (
    Peaks2 as Peaks2,
)
from pyspectrum.fit2ders import (
    _axes as _axes,
)
from pyspectrum.fit2ders import (
    _below as _below,
)
from pyspectrum.fit2ders import (
    _by_slope as _by_slope,
)
from pyspectrum.fit2ders import (
    _names as _names,
)
from pyspectrum.fit2ders import (
    _peak_bend as _peak_bend,
)
from pyspectrum.fit2ders import (
    _peak_by_sigma as _peak_by_sigma,
)
from pyspectrum.fit2ders import (
    _ridge_by_sigma as _ridge_by_sigma,
)
from pyspectrum.fit2ders import (
    _sigma_step as _sigma_step,
)
from pyspectrum.fit2ders import (
    _sigma_tail as _sigma_tail,
)
from pyspectrum.fit2ders import (
    _sloped_by_sigma as _sloped_by_sigma,
)
from pyspectrum.fit2ders import (
    column as column,
)
from pyspectrum.fit2ders import (
    derbx as derbx,
)
from pyspectrum.fit2ders import (
    derdersigmax as derdersigmax,
)
from pyspectrum.fit2ders import (
    derfc as derfc,
)
from pyspectrum.fit2ders import (
    derro as derro,
)
from pyspectrum.fit2ders import (
    dersigmax as dersigmax,
)
from pyspectrum.fit2ders import (
    dersx as dersx,
)
from pyspectrum.fit2ders import (
    dersxy as dersxy,
)
from pyspectrum.fit2ders import (
    dertx as dertx,
)
from pyspectrum.fit2ders import (
    dertxy as dertxy,
)
from pyspectrum.fit2ders import (
    erfc as erfc,
)
from pyspectrum.fit2ders import (
    gauss2 as gauss2,
)
from pyspectrum.fit2ders import (
    interleaved as interleaved,
)
from pyspectrum.fit2ders import (
    near as near,
)
from pyspectrum.fit2ders import (
    offsets as offsets,
)
from pyspectrum.fit2ders import (
    pair as pair,
)
from pyspectrum.fit2ders import (
    peaksum as peaksum,
)
from pyspectrum.fit2ders import (
    plain as plain,
)
from pyspectrum.fit2ders import (
    tailed as tailed,
)
from pyspectrum.fit2ders import (
    txy_term as txy_term,
)
from pyspectrum.fit2ders import (
    within as within,
)

__all__ = [
    "Peaks2",
    "S2",
    "column",
    "derbx",
    "derdersigmax",
    "derfc",
    "derro",
    "dersigmax",
    "dersx",
    "dersxy",
    "dertx",
    "dertxy",
    "erfc",
    "gauss2",
    "interleaved",
    "near",
    "offsets",
    "pair",
    "peaksum",
    "plain",
    "tailed",
    "txy_term",
    "within",
]

import sys as _sys

_sys.modules[__name__] = _engine
