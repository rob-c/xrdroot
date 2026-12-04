"""Bessel functions of real order, as ``ROOT::Math``'s MathMore names them, from their integrals.

The implementation is the `pymaths` project (`pymaths.bessel`): ROOT's Bessel functions over NumPy
arrays, by their own series.

Each name is read off the project's module and assigned here, so a re-export is
exact - the object a caller here had is the object the project has - and the alias
at the end makes them one module, so a patch made through either name is seen.
"""

from __future__ import annotations

from pymaths import bessel as _engine
from pymaths.bessel import (
    _QUADRATURE as _QUADRATURE,
)
from pymaths.bessel import (
    CUTOFF as CUTOFF,
)
from pymaths.bessel import (
    NODES as NODES,
)
from pymaths.bessel import (
    _arguments as _arguments,
)
from pymaths.bessel import (
    _period as _period,
)
from pymaths.bessel import (
    _quadrature as _quadrature,
)
from pymaths.bessel import (
    _tail as _tail,
)
from pymaths.bessel import (
    cyl_bessel_i as cyl_bessel_i,
)
from pymaths.bessel import (
    cyl_bessel_j as cyl_bessel_j,
)
from pymaths.bessel import (
    cyl_bessel_k as cyl_bessel_k,
)
from pymaths.bessel import (
    sph_bessel as sph_bessel,
)

__all__ = [
    "CUTOFF",
    "NODES",
    "cyl_bessel_i",
    "cyl_bessel_j",
    "cyl_bessel_k",
    "sph_bessel",
]

import sys as _sys

_sys.modules[__name__] = _engine
