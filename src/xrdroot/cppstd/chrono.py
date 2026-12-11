"""``std::chrono``: durations that count in their units, and the clocks that time things.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import chrono as _engine
from pycxx.std.chrono import (
    NAMED as NAMED,
)
from pycxx.std.chrono import (
    RATIOS as RATIOS,
)
from pycxx.std.chrono import (
    Duration as Duration,
)
from pycxx.std.chrono import (
    TimePoint as TimePoint,
)
from pycxx.std.chrono import (
    _Casts as _Casts,
)
from pycxx.std.chrono import (
    _Chrono as _Chrono,
)
from pycxx.std.chrono import (
    _Clock as _Clock,
)
from pycxx.std.chrono import (
    _Durations as _Durations,
)
from pycxx.std.chrono import (
    _Kind as _Kind,
)
from pycxx.std.chrono import (
    _kind as _kind,
)
from pycxx.std.chrono import (
    _seconds as _seconds,
)
from pycxx.std.chrono import (
    _struct_of as _struct_of,
)
from pycxx.std.chrono import (
    _when as _when,
)
from pycxx.std.chrono import (
    c_time as c_time,
)
from pycxx.std.chrono import (
    chrono as chrono,
)
from pycxx.std.chrono import (
    formatted_time as formatted_time,
)
from pycxx.std.chrono import (
    gmtime as gmtime,
)
from pycxx.std.chrono import (
    localtime as localtime,
)
from pycxx.std.chrono import (
    strftime as strftime,
)
from pycxx.std.chrono import (
    tm as tm,
)

__all__ = [
    "Duration",
    "NAMED",
    "RATIOS",
    "TimePoint",
    "c_time",
    "chrono",
    "formatted_time",
    "gmtime",
    "localtime",
    "strftime",
    "tm",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
