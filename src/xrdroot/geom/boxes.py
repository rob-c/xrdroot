"""The bounding boxes ``ComputeBBox`` works out from a solid's own numbers.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.
"""

from __future__ import annotations

from pygeom import boxes as _engine
from pygeom.boxes import (
    boxed as boxed,
)
from pygeom.boxes import (
    crosses as crosses,
)
from pygeom.boxes import (
    hollow_sphere as hollow_sphere,
)
from pygeom.boxes import (
    sector as sector,
)

__all__ = [
    "boxed",
    "crosses",
    "hollow_sphere",
    "sector",
]

import sys as _sys

_sys.modules[__name__] = _engine
