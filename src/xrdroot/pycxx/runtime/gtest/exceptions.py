"""Which Python exceptions a C++ ``catch`` of a named type would have caught.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime.gtest import exceptions as _engine
from pycxx.runtime.gtest.exceptions import (
    CAUGHT as CAUGHT,
)
from pycxx.runtime.gtest.exceptions import (
    INTERNAL as INTERNAL,
)
from pycxx.runtime.gtest.exceptions import (
    LIBRARY as LIBRARY,
)
from pycxx.runtime.gtest.exceptions import (
    REFUSAL as REFUSAL,
)
from pycxx.runtime.gtest.exceptions import (
    CxxError as CxxError,
)
from pycxx.runtime.gtest.exceptions import (
    Unsupported as Unsupported,
)
from pycxx.runtime.gtest.exceptions import (
    adopt as adopt,
)
from pycxx.runtime.gtest.exceptions import (
    caught as caught,
)
from pycxx.runtime.gtest.exceptions import (
    internal as internal,
)
from pycxx.runtime.gtest.exceptions import (
    refusal as refusal,
)

__all__ = [
    "CAUGHT",
    "CxxError",
    "INTERNAL",
    "LIBRARY",
    "REFUSAL",
    "Unsupported",
    "adopt",
    "caught",
    "internal",
    "refusal",
]

import sys as _sys

_sys.modules[__name__] = _engine
