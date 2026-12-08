"""Operators a macro defines outside a class, and which one an expression calls.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.freeops import (
    BASE as BASE,
)
from pycxx.freeops import (
    BINARY as BINARY,
)
from pycxx.freeops import (
    CONVERTED as CONVERTED,
)
from pycxx.freeops import (
    EXACT as EXACT,
)
from pycxx.freeops import (
    OBJECT_FITS as OBJECT_FITS,
)
from pycxx.freeops import (
    TEMPLATE as TEMPLATE,
)
from pycxx.freeops import (
    TEMPLATED as TEMPLATED,
)
from pycxx.freeops import (
    UNARY as UNARY,
)
from pycxx.freeops import (
    UNKNOWN as UNKNOWN,
)
from pycxx.freeops import (
    ClassInfo as ClassInfo,
)
from pycxx.freeops import (
    CType as CType,
)
from pycxx.freeops import (
    FreeOperator as FreeOperator,
)
from pycxx.freeops import (
    Function as Function,
)
from pycxx.freeops import (
    Program as Program,
)
from pycxx.freeops import (
    _callable as _callable,
)
from pycxx.freeops import (
    _class_fit as _class_fit,
)
from pycxx.freeops import (
    _fit as _fit,
)
from pycxx.freeops import (
    _fits as _fits,
)
from pycxx.freeops import (
    _instance_of as _instance_of,
)
from pycxx.freeops import (
    _object as _object,
)
from pycxx.freeops import (
    _plain as _plain,
)
from pycxx.freeops import (
    _plain_fit as _plain_fit,
)
from pycxx.freeops import (
    _same as _same,
)
from pycxx.freeops import (
    _steps as _steps,
)
from pycxx.freeops import (
    _templated as _templated,
)
from pycxx.freeops import (
    choose as choose,
)
from pycxx.freeops import (
    dataclass as dataclass,
)
from pycxx.freeops import (
    free_operators as free_operators,
)
from pycxx.freeops import (
    written_type as written_type,
)

from pycxx import freeops as _engine

__all__ = [
    "BASE",
    "BINARY",
    "CONVERTED",
    "CType",
    "ClassInfo",
    "EXACT",
    "FreeOperator",
    "Function",
    "OBJECT_FITS",
    "Program",
    "TEMPLATE",
    "TEMPLATED",
    "UNARY",
    "UNKNOWN",
    "choose",
    "dataclass",
    "free_operators",
    "written_type",
]

import sys as _sys

_sys.modules[__name__] = _engine
