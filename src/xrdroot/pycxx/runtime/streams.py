"""Compatibility imports preserve the generic implementation and its shared state.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import streams as _engine
from pycxx.runtime.streams import (
    FORMATTERS as FORMATTERS,
)
from pycxx.runtime.streams import (
    Manipulator as Manipulator,
)
from pycxx.runtime.streams import (
    _dereferenced as _dereferenced,
)
from pycxx.runtime.streams import (
    _formatter as _formatter,
)
from pycxx.runtime.streams import (
    _is_floating as _is_floating,
)
from pycxx.runtime.streams import (
    _is_integer as _is_integer,
)
from pycxx.runtime.streams import (
    boolalpha as boolalpha,
)
from pycxx.runtime.streams import (
    cerr as cerr,
)
from pycxx.runtime.streams import (
    clog as clog,
)
from pycxx.runtime.streams import (
    cout as cout,
)
from pycxx.runtime.streams import (
    dec as dec,
)
from pycxx.runtime.streams import (
    defaultfloat as defaultfloat,
)
from pycxx.runtime.streams import (
    endl as endl,
)
from pycxx.runtime.streams import (
    fixed as fixed,
)
from pycxx.runtime.streams import (
    flush as flush,
)
from pycxx.runtime.streams import (
    hex as hex,
)
from pycxx.runtime.streams import (
    ios as ios,
)
from pycxx.runtime.streams import (
    left as left,
)
from pycxx.runtime.streams import (
    noboolalpha as noboolalpha,
)
from pycxx.runtime.streams import (
    noshowpos as noshowpos,
)
from pycxx.runtime.streams import (
    oct as oct,
)
from pycxx.runtime.streams import (
    ofstream as ofstream,
)
from pycxx.runtime.streams import (
    ostream as ostream,
)
from pycxx.runtime.streams import (
    ostringstream as ostringstream,
)
from pycxx.runtime.streams import (
    right as right,
)
from pycxx.runtime.streams import (
    scientific as scientific,
)
from pycxx.runtime.streams import (
    setfill as setfill,
)
from pycxx.runtime.streams import (
    setprecision as setprecision,
)
from pycxx.runtime.streams import (
    setw as setw,
)
from pycxx.runtime.streams import (
    showpos as showpos,
)
from pycxx.runtime.streams import (
    stream_formatter as stream_formatter,
)

__all__ = [
    "FORMATTERS",
    "Manipulator",
    "boolalpha",
    "cerr",
    "clog",
    "cout",
    "dec",
    "defaultfloat",
    "endl",
    "fixed",
    "flush",
    "hex",
    "ios",
    "left",
    "noboolalpha",
    "noshowpos",
    "oct",
    "ofstream",
    "ostream",
    "ostringstream",
    "right",
    "scientific",
    "setfill",
    "setprecision",
    "setw",
    "showpos",
    "stream_formatter",
]

import sys as _sys

_sys.modules[__name__] = _engine
