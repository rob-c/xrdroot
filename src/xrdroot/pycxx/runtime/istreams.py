"""What a translation reads input with: the standard's streams, from :mod:`cppstd`.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import istreams as _engine
from pycxx.runtime.istreams import (
    KINDS as KINDS,
)
from pycxx.runtime.istreams import (
    PATTERNS as PATTERNS,
)
from pycxx.runtime.istreams import (
    extracted as extracted,
)
from pycxx.runtime.istreams import (
    find_if as find_if,
)
from pycxx.runtime.istreams import (
    ifstream as ifstream,
)
from pycxx.runtime.istreams import (
    istream as istream,
)
from pycxx.runtime.istreams import (
    istringstream as istringstream,
)
from pycxx.runtime.istreams import (
    stream_after as stream_after,
)
from pycxx.runtime.istreams import (
    stream_rest as stream_rest,
)

__all__ = [
    "KINDS",
    "PATTERNS",
    "extracted",
    "find_if",
    "ifstream",
    "istream",
    "istringstream",
    "stream_after",
    "stream_rest",
]

import sys as _sys

_sys.modules[__name__] = _engine
