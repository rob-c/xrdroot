"""GoogleTest's macros, as C++ the translator already reads: what ``gtest/gtest.h`` defines.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.gtest_macros import (
    CHECKS as CHECKS,
)
from pycxx.gtest_macros import (
    COMPARISONS as COMPARISONS,
)
from pycxx.gtest_macros import (
    FIXED as FIXED,
)
from pycxx.gtest_macros import (
    HEADERS as HEADERS,
)
from pycxx.gtest_macros import (
    PRELUDE as PRELUDE,
)
from pycxx.gtest_macros import (
    REFUSED as REFUSED,
)
from pycxx.gtest_macros import (
    _assertions as _assertions,
)

from pycxx import gtest_macros as _engine

__all__ = [
    "CHECKS",
    "COMPARISONS",
    "FIXED",
    "HEADERS",
    "PRELUDE",
    "REFUSED",
]

import sys as _sys

_sys.modules[__name__] = _engine
