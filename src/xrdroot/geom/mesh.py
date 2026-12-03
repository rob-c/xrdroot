"""A shape's surface as points and faces: what is drawn, whatever draws it.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import mesh as _engine
from pygeom.mesh import (
    HEXAHEDRON_FACES as HEXAHEDRON_FACES,
)
from pygeom.mesh import (
    Mesh as Mesh,
)
from pygeom.mesh import (
    _phis as _phis,
)
from pygeom.mesh import (
    _ring as _ring,
)
from pygeom.mesh import (
    _Rings as _Rings,
)
from pygeom.mesh import (
    circle_profile as circle_profile,
)
from pygeom.mesh import (
    extrusion as extrusion,
)
from pygeom.mesh import (
    hexahedron as hexahedron,
)
from pygeom.mesh import (
    merged as merged,
)
from pygeom.mesh import (
    revolve as revolve,
)

__all__ = [
    "HEXAHEDRON_FACES",
    "Mesh",
    "circle_profile",
    "extrusion",
    "hexahedron",
    "merged",
    "revolve",
]

import sys as _sys

_sys.modules[__name__] = _engine
