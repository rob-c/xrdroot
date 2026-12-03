"""``TView3D``: how a lego or surface plot's three dimensions are laid flat.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import projection as _engine
from pygeom.projection import (
    AXIS_ENDS as AXIS_ENDS,
)
from pygeom.projection import (
    CORNER_ORDER as CORNER_ORDER,
)
from pygeom.projection import (
    RAD as RAD,
)
from pygeom.projection import (
    Angles as Angles,
)
from pygeom.projection import (
    Corners as Corners,
)
from pygeom.projection import (
    View3D as View3D,
)
from pygeom.projection import (
    _direction as _direction,
)
from pygeom.projection import (
    _rotation as _rotation,
)
from pygeom.projection import (
    _translation as _translation,
)

__all__ = [
    "AXIS_ENDS",
    "Angles",
    "CORNER_ORDER",
    "Corners",
    "RAD",
    "View3D",
]

import sys as _sys

_sys.modules[__name__] = _engine
