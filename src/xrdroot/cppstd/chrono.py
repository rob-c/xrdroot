"""``std::chrono``: durations that count in their units, and the clocks that time things.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import chrono as _engine
from pycppstd.chrono import (
    NAMED as NAMED,
)
from pycppstd.chrono import (
    RATIOS as RATIOS,
)
from pycppstd.chrono import (
    Duration as Duration,
)
from pycppstd.chrono import (
    TimePoint as TimePoint,
)
from pycppstd.chrono import (
    _Casts as _Casts,
)
from pycppstd.chrono import (
    _Chrono as _Chrono,
)
from pycppstd.chrono import (
    _Clock as _Clock,
)
from pycppstd.chrono import (
    _Durations as _Durations,
)
from pycppstd.chrono import (
    _Kind as _Kind,
)
from pycppstd.chrono import (
    _kind as _kind,
)
from pycppstd.chrono import (
    _seconds as _seconds,
)
from pycppstd.chrono import (
    _struct_of as _struct_of,
)
from pycppstd.chrono import (
    _when as _when,
)
from pycppstd.chrono import (
    c_time as c_time,
)
from pycppstd.chrono import (
    chrono as chrono,
)
from pycppstd.chrono import (
    formatted_time as formatted_time,
)
from pycppstd.chrono import (
    gmtime as gmtime,
)
from pycppstd.chrono import (
    localtime as localtime,
)
from pycppstd.chrono import (
    strftime as strftime,
)
from pycppstd.chrono import (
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
