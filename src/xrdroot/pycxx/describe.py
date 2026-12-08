"""A class of a translated program, described as its C++ declaration wrote it.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.describe import (
    POINTER as POINTER,
)
from pycxx.describe import (
    BaseClass as BaseClass,
)
from pycxx.describe import (
    ClassInfo as ClassInfo,
)
from pycxx.describe import (
    CType as CType,
)
from pycxx.describe import (
    Description as Description,
)
from pycxx.describe import (
    Function as Function,
)
from pycxx.describe import (
    Method as Method,
)
from pycxx.describe import (
    Path as Path,
)
from pycxx.describe import (
    Program as Program,
)
from pycxx.describe import (
    _described as _described,
)
from pycxx.describe import (
    _method as _method,
)
from pycxx.describe import (
    _signature as _signature,
)
from pycxx.describe import (
    _spelled as _spelled,
)
from pycxx.describe import (
    _template as _template,
)
from pycxx.describe import (
    active as active,
)
from pycxx.describe import (
    dataclass as dataclass,
)
from pycxx.describe import (
    described as described,
)
from pycxx.describe import (
    parse as parse,
)
from pycxx.describe import (
    preprocess as preprocess,
)
from pycxx.describe import (
    program_of as program_of,
)
from pycxx.describe import (
    qualified_names as qualified_names,
)
from pycxx.describe import (
    size_of as size_of,
)
from pycxx.describe import (
    spelled as spelled,
)
from pycxx.describe import (
    using as using,
)

from pycxx import describe as _engine

__all__ = [
    "BaseClass",
    "CType",
    "ClassInfo",
    "Description",
    "Function",
    "Method",
    "POINTER",
    "Path",
    "Program",
    "active",
    "dataclass",
    "described",
    "parse",
    "preprocess",
    "program_of",
    "qualified_names",
    "size_of",
    "spelled",
    "using",
]

import sys as _sys

_sys.modules[__name__] = _engine
