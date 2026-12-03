"""C's ``printf`` family as a translation calls it, from :mod:`cppstd`.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from importlib import import_module as _import_module

_engine = _import_module("pycxx.runtime.printf")
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    BITS as BITS,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    CONVERTERS as CONVERTERS,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    SPEC as SPEC,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _Arguments as _Arguments,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _character as _character,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _conversion as _conversion,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _decimal as _decimal,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _integer as _integer,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _pointer as _pointer,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _signed as _signed,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _spec as _spec,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _text as _text,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _unsigned as _unsigned,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    _value as _value,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    cformat as cformat,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    fprintf as fprintf,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    printf as printf,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    putchar as putchar,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    puts as puts,
)
from pycxx.runtime.printf import (  # noqa: E402 - after the engine is bound
    sprintf as sprintf,
)

__all__ = [
    "BITS",
    "CONVERTERS",
    "SPEC",
    "cformat",
    "fprintf",
    "printf",
    "putchar",
    "puts",
    "sprintf",
]

import sys as _sys  # noqa: E402 - after the engine is bound

_sys.modules[__name__] = _engine
