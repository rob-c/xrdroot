"""``<thread>``, ``<mutex>``, ``<atomic>`` and ``<condition_variable>`` over Python's threading.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import threads as _engine
from pycxx.std.threads import (
    _processors as _processors,
)
from pycxx.std.threads import (
    _ThisThread as _ThisThread,
)
from pycxx.std.threads import (
    atomic as atomic,
)
from pycxx.std.threads import (
    condition_variable as condition_variable,
)
from pycxx.std.threads import (
    cref as cref,
)
from pycxx.std.threads import (
    lock_guard as lock_guard,
)
from pycxx.std.threads import (
    mutex as mutex,
)
from pycxx.std.threads import (
    recursive_mutex as recursive_mutex,
)
from pycxx.std.threads import (
    ref as ref,
)
from pycxx.std.threads import (
    scoped_lock as scoped_lock,
)
from pycxx.std.threads import (
    this_thread as this_thread,
)
from pycxx.std.threads import (
    thread as thread,
)
from pycxx.std.threads import (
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


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
