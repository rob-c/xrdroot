"""Compatibility imports retain generic standard-library objects and state.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import threads as _engine
from pycxx.runtime.threads import (
    _ThisThread as _ThisThread,
)
from pycxx.runtime.threads import (
    atomic as atomic,
)
from pycxx.runtime.threads import (
    condition_variable as condition_variable,
)
from pycxx.runtime.threads import (
    cref as cref,
)
from pycxx.runtime.threads import (
    lock_guard as lock_guard,
)
from pycxx.runtime.threads import (
    mutex as mutex,
)
from pycxx.runtime.threads import (
    recursive_mutex as recursive_mutex,
)
from pycxx.runtime.threads import (
    ref as ref,
)
from pycxx.runtime.threads import (
    scoped_lock as scoped_lock,
)
from pycxx.runtime.threads import (
    this_thread as this_thread,
)
from pycxx.runtime.threads import (
    thread as thread,
)
from pycxx.runtime.threads import (
    unique_lock as unique_lock,
)

__all__ = [
    "atomic",
    "condition_variable",
    "cref",
    "lock_guard",
    "mutex",
    "recursive_mutex",
    "ref",
    "scoped_lock",
    "this_thread",
    "thread",
    "unique_lock",
]

import sys as _sys

_sys.modules[__name__] = _engine
