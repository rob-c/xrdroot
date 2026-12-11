"""C++ type names, taken apart and put back together the way ROOT spells them.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import typenames as _engine
from pycxx.std.typenames import (
    DEFAULT_ARGUMENTS as DEFAULT_ARGUMENTS,
)
from pycxx.std.typenames import (
    DROP_STD as DROP_STD,
)
from pycxx.std.typenames import (
    STRING_TEMPLATES as STRING_TEMPLATES,
)
from pycxx.std.typenames import (
    TypeName as TypeName,
)
from pycxx.std.typenames import (
    _arguments as _arguments,
)
from pycxx.std.typenames import (
    _const_hoisted as _const_hoisted,
)
from pycxx.std.typenames import (
    _converted as _converted,
)
from pycxx.std.typenames import (
    _is_standard as _is_standard,
)
from pycxx.std.typenames import (
    _matching as _matching,
)
from pycxx.std.typenames import (
    _own_const as _own_const,
)
from pycxx.std.typenames import (
    _shortened as _shortened,
)
from pycxx.std.typenames import (
    dataclass as dataclass,
)
from pycxx.std.typenames import (
    field as field,
)
from pycxx.std.typenames import (
    name_for_io as name_for_io,
)
from pycxx.std.typenames import (
    normalize_name as normalize_name,
)
from pycxx.std.typenames import (
    parse as parse,
)
from pycxx.std.typenames import (
    render as render,
)
from pycxx.std.typenames import (
    short_type as short_type,
)

__all__ = [
    "DEFAULT_ARGUMENTS",
    "DROP_STD",
    "STRING_TEMPLATES",
    "TypeName",
    "dataclass",
    "field",
    "name_for_io",
    "normalize_name",
    "parse",
    "render",
    "short_type",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
