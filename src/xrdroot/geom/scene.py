"""What a geometry draws: each visible volume's surface where it sits, and how it looks.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import scene as _engine
from pygeom.scene import (
    Mesh as Mesh,
)
from pygeom.scene import (
    Solid as Solid,
)
from pygeom.scene import (
    dataclass as dataclass,
)
from pygeom.scene import (
    extent as extent,
)
from pygeom.scene import (
    points_of as points_of,
)

__all__ = [
    "Mesh",
    "Solid",
    "dataclass",
    "extent",
    "points_of",
]

import sys as _sys

_sys.modules[__name__] = _engine
