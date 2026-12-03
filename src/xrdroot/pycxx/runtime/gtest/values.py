"""Values as GoogleTest prints and compares them: ``PrintToString``, equality, and ULPs.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime.gtest import values as _engine
from pycxx.runtime.gtest.values import (
    ESCAPES as ESCAPES,
)
from pycxx.runtime.gtest.values import (
    SHOWN as SHOWN,
)
from pycxx.runtime.gtest.values import (
    _biased as _biased,
)
from pycxx.runtime.gtest.values import (
    _character as _character,
)
from pycxx.runtime.gtest.values import (
    _compound as _compound,
)
from pycxx.runtime.gtest.values import (
    _floating as _floating,
)
from pycxx.runtime.gtest.values import (
    almost_equal as almost_equal,
)
from pycxx.runtime.gtest.values import (
    equal as equal,
)
from pycxx.runtime.gtest.values import (
    show as show,
)
from pycxx.runtime.gtest.values import (
    text_of as text_of,
)
from pycxx.runtime.gtest.values import (
    ulps as ulps,
)

__all__ = [
    "ESCAPES",
    "SHOWN",
    "almost_equal",
    "equal",
    "show",
    "text_of",
    "ulps",
]

import sys as _sys

_sys.modules[__name__] = _engine
