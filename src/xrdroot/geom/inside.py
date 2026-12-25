"""Which points a solid holds, and how far its surface is: the arithmetic an overlap check needs.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import inside as _engine
from pygeom.inside import (
    depth as depth,
)
from pygeom.inside import (
    inside as inside,
)
from pygeom.inside import (
    sampled as sampled,
)

__all__ = ["depth", "inside", "sampled"]

import sys as _sys

_sys.modules[__name__] = _engine
