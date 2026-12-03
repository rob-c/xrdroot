"""How a geometry drawn in a pad is seen: ``TView3D``'s perspective, as ``TGeoPainter`` sets it.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import view as _engine
from pygeom.view import (
    BEHIND as BEHIND,
)
from pygeom.view import (
    RAD as RAD,
)
from pygeom.view import (
    ParallelView as ParallelView,
)
from pygeom.view import (
    PerspectiveView as PerspectiveView,
)
from pygeom.view import (
    make_view as make_view,
)

__all__ = [
    "BEHIND",
    "ParallelView",
    "PerspectiveView",
    "RAD",
    "make_view",
]

import sys as _sys

_sys.modules[__name__] = _engine
