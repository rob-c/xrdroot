"""``printf`` and its family, printing exactly what C's would.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import printf as _engine
from pycppstd.printf import (
    BITS as BITS,
)
from pycppstd.printf import (
    CONVERTERS as CONVERTERS,
)
from pycppstd.printf import (
    SPEC as SPEC,
)
from pycppstd.printf import (
    _Arguments as _Arguments,
)
from pycppstd.printf import (
    _character as _character,
)
from pycppstd.printf import (
    _conversion as _conversion,
)
from pycppstd.printf import (
    _decimal as _decimal,
)
from pycppstd.printf import (
    _integer as _integer,
)
from pycppstd.printf import (
    _pointer as _pointer,
)
from pycppstd.printf import (
    _signed as _signed,
)
from pycppstd.printf import (
    _spec as _spec,
)
from pycppstd.printf import (
    _text as _text,
)
from pycppstd.printf import (
    _unsigned as _unsigned,
)
from pycppstd.printf import (
    _value as _value,
)
from pycppstd.printf import (
    address_of as address_of,
)
from pycppstd.printf import (
    cformat as cformat,
)
from pycppstd.printf import (
    fprintf as fprintf,
)
from pycppstd.printf import (
    printf as printf,
)
from pycppstd.printf import (
    putchar as putchar,
)
from pycppstd.printf import (
    puts as puts,
)
from pycppstd.printf import (
    sprintf as sprintf,
)
from pycppstd.printf import (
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
