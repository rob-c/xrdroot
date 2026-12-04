"""Each of ROOT's solids as a :class:`~.mesh.Mesh`, from the parameters ``TGeo`` gives it.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import shapes as _engine
from pygeom.shapes import (
    PROFILE_STEPS as PROFILE_STEPS,
)
from pygeom.shapes import (
    Mesh as Mesh,
)
from pygeom.shapes import (
    _old_face as _old_face,
)
from pygeom.shapes import (
    _profile as _profile,
)
from pygeom.shapes import (
    _rings as _rings,
)
from pygeom.shapes import (
    _span as _span,
)
from pygeom.shapes import (
    _trap_corners as _trap_corners,
)
from pygeom.shapes import (
    arb8 as arb8,
)
from pygeom.shapes import (
    box as box,
)
from pygeom.shapes import (
    circle_profile as circle_profile,
)
from pygeom.shapes import (
    cone as cone,
)
from pygeom.shapes import (
    ctub as ctub,
)
from pygeom.shapes import (
    eltu as eltu,
)
from pygeom.shapes import (
    extrusion as extrusion,
)
from pygeom.shapes import (
    gtra as gtra,
)
from pygeom.shapes import (
    hexahedron as hexahedron,
)
from pygeom.shapes import (
    hype as hype,
)
from pygeom.shapes import (
    old_gtra as old_gtra,
)
from pygeom.shapes import (
    para as para,
)
from pygeom.shapes import (
    paraboloid as paraboloid,
)
from pygeom.shapes import (
    pcon as pcon,
)
from pygeom.shapes import (
    pgon as pgon,
)
from pygeom.shapes import (
    revolve as revolve,
)
from pygeom.shapes import (
    sphere as sphere,
)
from pygeom.shapes import (
    tessellated as tessellated,
)
from pygeom.shapes import (
    torus as torus,
)
from pygeom.shapes import (
    trap as trap,
)
from pygeom.shapes import (
    trd1 as trd1,
)
from pygeom.shapes import (
    trd2 as trd2,
)
from pygeom.shapes import (
    tube as tube,
)
from pygeom.shapes import (
    xtru as xtru,
)

__all__ = [
    "Mesh",
    "PROFILE_STEPS",
    "arb8",
    "box",
    "circle_profile",
    "cone",
    "ctub",
    "eltu",
    "extrusion",
    "gtra",
    "hexahedron",
    "hype",
    "old_gtra",
    "para",
    "paraboloid",
    "pcon",
    "pgon",
    "revolve",
    "sphere",
    "tessellated",
    "torus",
    "trap",
    "trd1",
    "trd2",
    "tube",
    "xtru",
]

import sys as _sys

_sys.modules[__name__] = _engine
