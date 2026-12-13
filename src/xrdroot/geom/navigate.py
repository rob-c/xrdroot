"""Which volume a point is in, and where a ray goes from there: ``TGeoNavigator``'s arithmetic.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.
"""

from __future__ import annotations

from pygeom import navigate as _engine
from pygeom.navigate import (
    BIG as BIG,
)
from pygeom.navigate import (
    TOLERANCE as TOLERANCE,
)
from pygeom.navigate import (
    UNTURNED as UNTURNED,
)
from pygeom.navigate import (
    Block as Block,
)
from pygeom.navigate import (
    Frame as Frame,
)
from pygeom.navigate import (
    Navigator as Navigator,
)
from pygeom.navigate import (
    Place as Place,
)
from pygeom.navigate import (
    Priority as Priority,
)
from pygeom.navigate import (
    Track as Track,
)
from pygeom.navigate import (
    Volume as Volume,
)
from pygeom.navigate import (
    names_of as names_of,
)
from pygeom.navigate import (
    placed_box as placed_box,
)

__all__ = [
    "BIG",
    "TOLERANCE",
    "UNTURNED",
    "Block",
    "Frame",
    "Navigator",
    "Place",
    "Priority",
    "Track",
    "Volume",
    "names_of",
    "placed_box",
]

import sys as _sys

_sys.modules[__name__] = _engine
