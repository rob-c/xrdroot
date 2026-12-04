"""A Wavefront ``.obj`` file's vertices and faces, read as ``TGeoTessellated`` reads one.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import wavefront as _engine
from pygeom.wavefront import (
    FEWEST_FACES as FEWEST_FACES,
)
from pygeom.wavefront import (
    ObjError as ObjError,
)
from pygeom.wavefront import (
    Path as Path,
)
from pygeom.wavefront import (
    _face as _face,
)
from pygeom.wavefront import (
    _vertex as _vertex,
)
from pygeom.wavefront import (
    read_obj as read_obj,
)

__all__ = [
    "FEWEST_FACES",
    "ObjError",
    "Path",
    "read_obj",
]

import sys as _sys

_sys.modules[__name__] = _engine
