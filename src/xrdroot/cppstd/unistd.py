"""``<unistd.h>``: the POSIX calls a C++ program makes that this kit has.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import unistd as _engine
from pycppstd.unistd import (
    IN_CHILD as IN_CHILD,
)
from pycppstd.unistd import (
    _mkstemp as _mkstemp,
)
from pycppstd.unistd import (
    exit_process as exit_process,
)
from pycppstd.unistd import (
    fork as fork,
)
from pycppstd.unistd import (
    getpid as getpid,
)
from pycppstd.unistd import (
    mark_child as mark_child,
)
from pycppstd.unistd import (
    mkstemp as mkstemp,
)
from pycppstd.unistd import (
    mkstemp_name as mkstemp_name,
)
from pycppstd.unistd import (
    symlink as symlink,
)
from pycppstd.unistd import (
    usleep as usleep,
)
from pycppstd.unistd import (
    waitpid as waitpid,
)

__all__ = [
    "IN_CHILD",
    "exit_process",
    "fork",
    "getpid",
    "mark_child",
    "mkstemp",
    "mkstemp_name",
    "symlink",
    "usleep",
    "waitpid",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
