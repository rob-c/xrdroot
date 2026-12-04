"""Where a volume sits in its mother: a rotation and a translation, as ``TGeoMatrix`` keeps them.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import matrix as _engine
from pygeom.matrix import (
    DEGRAD as DEGRAD,
)
from pygeom.matrix import (
    EULER_POLE as EULER_POLE,
)
from pygeom.matrix import (
    IDENTITY as IDENTITY,
)
from pygeom.matrix import (
    SNAP as SNAP,
)
from pygeom.matrix import (
    Matrix as Matrix,
)
from pygeom.matrix import (
    _snapped as _snapped,
)

__all__ = [
    "DEGRAD",
    "EULER_POLE",
    "IDENTITY",
    "Matrix",
    "SNAP",
]

import sys as _sys

_sys.modules[__name__] = _engine
