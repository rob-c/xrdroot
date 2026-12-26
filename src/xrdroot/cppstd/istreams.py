"""``std::ifstream`` and ``std::istringstream``: reading numbers and words as ``>>`` does.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import istreams as _engine
from pycxx.std.istreams import (
    KINDS as KINDS,
)
from pycxx.std.istreams import (
    PATTERNS as PATTERNS,
)
from pycxx.std.istreams import (
    Path as Path,
)
from pycxx.std.istreams import (
    extracted as extracted,
)
from pycxx.std.istreams import (
    find_if as find_if,
)
from pycxx.std.istreams import (
    ifstream as ifstream,
)
from pycxx.std.istreams import (
    istream as istream,
)
from pycxx.std.istreams import (
    istream_iterator as istream_iterator,
)
from pycxx.std.istreams import (
    istringstream as istringstream,
)
from pycxx.std.istreams import (
    stream_after as stream_after,
)
from pycxx.std.istreams import (
    stream_rest as stream_rest,
)

__all__ = [
    "KINDS",
    "PATTERNS",
    "Path",
    "extracted",
    "find_if",
    "ifstream",
    "istream",
    "istream_iterator",
    "istringstream",
    "stream_after",
    "stream_rest",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
