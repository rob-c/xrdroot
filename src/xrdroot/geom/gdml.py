"""GDML, the XML geometry description ``TGDMLParse`` reads into a ``TGeoManager``.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import gdml as _engine
from pygeom.gdml import (
    BOOLEANS as BOOLEANS,
)
from pygeom.gdml import (
    DENSITY_UNITS as DENSITY_UNITS,
)
from pygeom.gdml import (
    ROWS as ROWS,
)
from pygeom.gdml import (
    SOLIDS as SOLIDS,
)
from pygeom.gdml import (
    BorderSurface as BorderSurface,
)
from pygeom.gdml import (
    Counts as Counts,
)
from pygeom.gdml import (
    Element as Element,
)
from pygeom.gdml import (
    GdmlError as GdmlError,
)
from pygeom.gdml import (
    Geometry as Geometry,
)
from pygeom.gdml import (
    Isotope as Isotope,
)
from pygeom.gdml import (
    Material as Material,
)
from pygeom.gdml import (
    Matrix as Matrix,
)
from pygeom.gdml import (
    OpticalSurface as OpticalSurface,
)
from pygeom.gdml import (
    Placement as Placement,
)
from pygeom.gdml import (
    SkinSurface as SkinSurface,
)
from pygeom.gdml import (
    Solid as Solid,
)
from pygeom.gdml import (
    Volume as Volume,
)
from pygeom.gdml import (
    read as read,
)
from pygeom.gdml import (
    text as text,
)
from pygeom.gdml import (
    write as write,
)

__all__ = [
    "BOOLEANS",
    "DENSITY_UNITS",
    "ROWS",
    "SOLIDS",
    "BorderSurface",
    "Counts",
    "Element",
    "GdmlError",
    "Geometry",
    "Isotope",
    "Material",
    "Matrix",
    "OpticalSurface",
    "Placement",
    "SkinSurface",
    "Solid",
    "Volume",
    "read",
    "text",
    "write",
]

import sys as _sys

_sys.modules[__name__] = _engine
