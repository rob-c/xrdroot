"""The Legendre polynomials of ``ROOT::Math``: plain, associated and spherical.

The implementation is the `pymaths` project (`pymaths.legendres`): Legendre, associated Legendre
and spherical harmonic polynomials, by their recurrences.

Each name is read off the project's module and assigned here, so a re-export is
exact - the object a caller here had is the object the project has - and the alias
at the end makes them one module, so a patch made through either name is seen.
"""

from __future__ import annotations

from pymaths import legendres as _engine
from pymaths.legendres import (
    assoc_legendre as assoc_legendre,
)
from pymaths.legendres import (
    legendre as legendre,
)
from pymaths.legendres import (
    sph_legendre as sph_legendre,
)

__all__ = [
    "assoc_legendre",
    "legendre",
    "sph_legendre",
]

import sys as _sys

_sys.modules[__name__] = _engine
