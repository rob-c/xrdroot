"""What a library built on C++ adds to the language: the dialect a program is translated in.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.dialect import (
    _ACTIVE as _ACTIVE,
)
from pycxx.dialect import (
    CXX as CXX,
)
from pycxx.dialect import (
    GTEST as GTEST,
)
from pycxx.dialect import (
    NEVER as NEVER,
)
from pycxx.dialect import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pycxx.dialect import (
    AbstractContextManager as AbstractContextManager,
)
from pycxx.dialect import (
    ContextVar as ContextVar,
)
from pycxx.dialect import (
    Dialect as Dialect,
)
from pycxx.dialect import (
    Path as Path,
)
from pycxx.dialect import (
    Prelude as Prelude,
)
from pycxx.dialect import (
    _no_session as _no_session,
)
from pycxx.dialect import (
    _no_spelling as _no_spelling,
)
from pycxx.dialect import (
    _nothing_loaded as _nothing_loaded,
)
from pycxx.dialect import (
    _nothing_noted as _nothing_noted,
)
from pycxx.dialect import (
    _nothing_parsed as _nothing_parsed,
)
from pycxx.dialect import (
    _nothing_shown as _nothing_shown,
)
from pycxx.dialect import (
    _status as _status,
)
from pycxx.dialect import (
    active as active,
)
from pycxx.dialect import (
    cached_property as cached_property,
)
from pycxx.dialect import (
    contextmanager as contextmanager,
)
from pycxx.dialect import (
    dataclass as dataclass,
)
from pycxx.dialect import (
    field as field,
)
from pycxx.dialect import (
    nullcontext as nullcontext,
)
from pycxx.dialect import (
    using as using,
)

from pycxx import dialect as _engine

__all__ = [
    "AbstractContextManager",
    "CXX",
    "ContextVar",
    "Dialect",
    "GTEST",
    "NEVER",
    "Path",
    "Prelude",
    "TYPE_CHECKING",
    "active",
    "cached_property",
    "contextmanager",
    "dataclass",
    "field",
    "nullcontext",
    "using",
]

import sys as _sys

_sys.modules[__name__] = _engine
