"""POSIX's ``<unistd.h>``, as a translation calls it, from :mod:`cppstd.unistd`.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import unistd as _engine
from pycxx.runtime.unistd import (
    exit_process as exit_process,
)
from pycxx.runtime.unistd import (
    fork as fork,
)
from pycxx.runtime.unistd import (
    getpid as getpid,
)
from pycxx.runtime.unistd import (
    mark_child as mark_child,
)
from pycxx.runtime.unistd import (
    mkstemp as mkstemp,
)
from pycxx.runtime.unistd import (
    mkstemp_name as mkstemp_name,
)
from pycxx.runtime.unistd import (
    symlink as symlink,
)
from pycxx.runtime.unistd import (
    usleep as usleep,
)
from pycxx.runtime.unistd import (
    waitpid as waitpid,
)

__all__ = [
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

import sys as _sys

_sys.modules[__name__] = _engine
