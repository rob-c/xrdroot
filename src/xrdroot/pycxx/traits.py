"""``<type_traits>`` asked of types that are known: ``std::is_same_v<T, int>`` as a constant.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.traits import (
    BINARY as BINARY,
)
from pycxx.traits import (
    FLOATING as FLOATING,
)
from pycxx.traits import (
    INTEGRAL as INTEGRAL,
)
from pycxx.traits import (
    UNARY as UNARY,
)
from pycxx.traits import (
    CType as CType,
)
from pycxx.traits import (
    Name as Name,
)
from pycxx.traits import (
    _class as _class,
)
from pycxx.traits import (
    _derives as _derives,
)
from pycxx.traits import (
    _enum as _enum,
)
from pycxx.traits import (
    _named as _named,
)
from pycxx.traits import (
    _number as _number,
)
from pycxx.traits import (
    _plain as _plain,
)
from pycxx.traits import (
    _spelling as _spelling,
)
from pycxx.traits import (
    _types as _types,
)
from pycxx.traits import (
    _unsigned as _unsigned,
)
from pycxx.traits import (
    is_trait as is_trait,
)
from pycxx.traits import (
    trait as trait,
)

from pycxx import traits as _engine

__all__ = [
    "BINARY",
    "CType",
    "FLOATING",
    "INTEGRAL",
    "Name",
    "UNARY",
    "is_trait",
    "trait",
]

import sys as _sys

_sys.modules[__name__] = _engine
