"""``printf`` and its family, printing exactly what C's would.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import printf as _engine
from pycxx.std.printf import (
    BITS as BITS,
)
from pycxx.std.printf import (
    CONVERTERS as CONVERTERS,
)
from pycxx.std.printf import (
    SPEC as SPEC,
)
from pycxx.std.printf import (
    _Arguments as _Arguments,
)
from pycxx.std.printf import (
    _character as _character,
)
from pycxx.std.printf import (
    _conversion as _conversion,
)
from pycxx.std.printf import (
    _decimal as _decimal,
)
from pycxx.std.printf import (
    _integer as _integer,
)
from pycxx.std.printf import (
    _pointer as _pointer,
)
from pycxx.std.printf import (
    _signed as _signed,
)
from pycxx.std.printf import (
    _spec as _spec,
)
from pycxx.std.printf import (
    _text as _text,
)
from pycxx.std.printf import (
    _unsigned as _unsigned,
)
from pycxx.std.printf import (
    _value as _value,
)
from pycxx.std.printf import (
    address_of as address_of,
)
from pycxx.std.printf import (
    cformat as cformat,
)
from pycxx.std.printf import (
    fprintf as fprintf,
)
from pycxx.std.printf import (
    printf as printf,
)
from pycxx.std.printf import (
    putchar as putchar,
)
from pycxx.std.printf import (
    puts as puts,
)
from pycxx.std.printf import (
    sprintf as sprintf,
)
from pycxx.std.printf import (
    standard as standard,
)

__all__ = [
    "BITS",
    "CONVERTERS",
    "SPEC",
    "address_of",
    "cformat",
    "fprintf",
    "printf",
    "putchar",
    "puts",
    "sprintf",
    "standard",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
