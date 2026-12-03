"""What the test being run has come to, and the failure being reported as it is written.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime.gtest import state as _engine
from pycxx.runtime.gtest.state import (
    STATE as STATE,
)
from pycxx.runtime.gtest.state import (
    Note as Note,
)
from pycxx.runtime.gtest.state import (
    Result as Result,
)
from pycxx.runtime.gtest.state import (
    State as State,
)
from pycxx.runtime.gtest.state import (
    cxx as cxx,
)
from pycxx.runtime.gtest.state import (
    dataclass as dataclass,
)
from pycxx.runtime.gtest.state import (
    field as field,
)
from pycxx.runtime.gtest.state import (
    flush as flush,
)
from pycxx.runtime.gtest.state import (
    ostringstream as ostringstream,
)
from pycxx.runtime.gtest.state import (
    pending as pending,
)
from pycxx.runtime.gtest.state import (
    report as report,
)
from pycxx.runtime.gtest.state import (
    skip as skip,
)
from pycxx.runtime.gtest.state import (
    trace as trace,
)

__all__ = [
    "Note",
    "Result",
    "STATE",
    "State",
    "cxx",
    "dataclass",
    "field",
    "flush",
    "ostringstream",
    "pending",
    "report",
    "skip",
    "trace",
]

import sys as _sys

_sys.modules[__name__] = _engine
