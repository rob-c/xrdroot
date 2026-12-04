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
    _ATTRIBUTES as _ATTRIBUTES,
)
from pygeom.gdml import (
    _HEADER as _HEADER,
)
from pygeom.gdml import (
    _SECTIONS as _SECTIONS,
)
from pygeom.gdml import (
    _SHAPES as _SHAPES,
)
from pygeom.gdml import (
    ANGLE_UNITS as ANGLE_UNITS,
)
from pygeom.gdml import (
    DENSITY_UNITS as DENSITY_UNITS,
)
from pygeom.gdml import (
    LENGTH_UNITS as LENGTH_UNITS,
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
    Material as Material,
)
from pygeom.gdml import (
    Path as Path,
)
from pygeom.gdml import (
    Placement as Placement,
)
from pygeom.gdml import (
    Solid as Solid,
)
from pygeom.gdml import (
    Volume as Volume,
)
from pygeom.gdml import (
    _at as _at,
)
from pygeom.gdml import (
    _attributes as _attributes,
)
from pygeom.gdml import (
    _define as _define,
)
from pygeom.gdml import (
    _element as _element,
)
from pygeom.gdml import (
    _fraction as _fraction,
)
from pygeom.gdml import (
    _generated as _generated,
)
from pygeom.gdml import (
    _given as _given,
)
from pygeom.gdml import (
    _materials as _materials,
)
from pygeom.gdml import (
    _named as _named,
)
from pygeom.gdml import (
    _number as _number,
)
from pygeom.gdml import (
    _operand_place as _operand_place,
)
from pygeom.gdml import (
    _ordered as _ordered,
)
from pygeom.gdml import (
    _place_name as _place_name,
)
from pygeom.gdml import (
    _placements as _placements,
)
from pygeom.gdml import (
    _places as _places,
)
from pygeom.gdml import (
    _ref as _ref,
)
from pygeom.gdml import (
    _scaled as _scaled,
)
from pygeom.gdml import (
    _section as _section,
)
from pygeom.gdml import (
    _setup as _setup,
)
from pygeom.gdml import (
    _shape as _shape,
)
from pygeom.gdml import (
    _solids as _solids,
)
from pygeom.gdml import (
    _tag as _tag,
)
from pygeom.gdml import (
    _triple as _triple,
)
from pygeom.gdml import (
    _volumes as _volumes,
)
from pygeom.gdml import (
    _written_define as _written_define,
)
from pygeom.gdml import (
    _written_materials as _written_materials,
)
from pygeom.gdml import (
    _written_placement as _written_placement,
)
from pygeom.gdml import (
    _written_solids as _written_solids,
)
from pygeom.gdml import (
    _written_subtraction as _written_subtraction,
)
from pygeom.gdml import (
    _written_volumes as _written_volumes,
)
from pygeom.gdml import (
    dataclass as dataclass,
)
from pygeom.gdml import (
    field as field,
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
    "ANGLE_UNITS",
    "Counts",
    "DENSITY_UNITS",
    "Element",
    "GdmlError",
    "Geometry",
    "LENGTH_UNITS",
    "Material",
    "Path",
    "Placement",
    "Solid",
    "Volume",
    "dataclass",
    "field",
    "read",
    "text",
    "write",
]

import sys as _sys

_sys.modules[__name__] = _engine
