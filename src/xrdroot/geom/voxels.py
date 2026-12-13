"""The slices ``TGeoVoxelFinder`` keeps of a volume: which daughters lie where.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.
"""

from __future__ import annotations

from pygeom import voxels as _engine
from pygeom.voxels import (
    Slices as Slices,
)
from pygeom.voxels import (
    extent as extent,
)
from pygeom.voxels import (
    overlapping as overlapping,
)
from pygeom.voxels import (
    placed_boxes as placed_boxes,
)
from pygeom.voxels import (
    sliced as sliced,
)

__all__ = [
    "Slices",
    "extent",
    "overlapping",
    "placed_boxes",
    "sliced",
]

import sys as _sys

_sys.modules[__name__] = _engine
