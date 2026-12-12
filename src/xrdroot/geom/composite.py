"""``TGeoCompositeShape``'s Boolean expressions: ``"(A:t1+B:t2)-C"`` read into a tree.

The implementation is the pygeom project - the geometry arithmetic of solids, placements, meshes,
scenes and views over NumPy, which knows nothing of ROOT; this module re-exports it name by name
and then aliases itself to it, so a caller here and a caller there share one module object and one
set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pygeom import composite as _engine
from pygeom.composite import (
    _NAME as _NAME,
)
from pygeom.composite import (
    _TOKEN as _TOKEN,
)
from pygeom.composite import (
    Joined as Joined,
)
from pygeom.composite import (
    Leaf as Leaf,
)
from pygeom.composite import (
    Node as Node,
)
from pygeom.composite import (
    _Reader as _Reader,
)
from pygeom.composite import (
    _tokens as _tokens,
)
from pygeom.composite import (
    leaves as leaves,
)
from pygeom.composite import (
    parse as parse,
)

__all__ = [
    "Joined",
    "Leaf",
    "Node",
    "leaves",
    "parse",
]

import sys as _sys

_sys.modules[__name__] = _engine
