"""Compatibility imports retain generic standard-library objects and state.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from importlib import import_module as _import_module

_engine = _import_module("pycxx.runtime.chrono")
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    NAMED as NAMED,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    RATIOS as RATIOS,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    Duration as Duration,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    TimePoint as TimePoint,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    _Casts as _Casts,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    _Chrono as _Chrono,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    _Clock as _Clock,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    _Durations as _Durations,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    _Kind as _Kind,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    _kind as _kind,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    _seconds as _seconds,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    c_time as c_time,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    chrono as chrono,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    formatted_time as formatted_time,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    gmtime as gmtime,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    localtime as localtime,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
    strftime as strftime,
)
from pycxx.runtime.chrono import (  # noqa: E402 - after the engine is bound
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

import sys as _sys  # noqa: E402 - after the engine is bound

_sys.modules[__name__] = _engine
