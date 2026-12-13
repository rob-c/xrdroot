"""Compatibility imports preserve the generic implementation and its shared state.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import strings as _engine
from pycxx.runtime.strings import (
    _compare as _compare,
)
from pycxx.runtime.strings import (
    _first as _first,
)
from pycxx.runtime.strings import (
    _last as _last,
)
from pycxx.runtime.strings import (
    _leading as _leading,
)
from pycxx.runtime.strings import (
    _same as _same,
)
from pycxx.runtime.strings import (
    atof as atof,
)
from pycxx.runtime.strings import (
    atoi as atoi,
)
from pycxx.runtime.strings import (
    atol as atol,
)
from pycxx.runtime.strings import (
    char_at as char_at,
)
from pycxx.runtime.strings import (
    char_pointer as char_pointer,
)
from pycxx.runtime.strings import (
    cstr as cstr,
)
from pycxx.runtime.strings import (
    find as find,
)
from pycxx.runtime.strings import (
    find_first_not_of as find_first_not_of,
)
from pycxx.runtime.strings import (
    find_first_of as find_first_of,
)
from pycxx.runtime.strings import (
    find_last_not_of as find_last_not_of,
)
from pycxx.runtime.strings import (
    find_last_of as find_last_of,
)
from pycxx.runtime.strings import (
    isalnum as isalnum,
)
from pycxx.runtime.strings import (
    isalpha as isalpha,
)
from pycxx.runtime.strings import (
    isblank as isblank,
)
from pycxx.runtime.strings import (
    iscntrl as iscntrl,
)
from pycxx.runtime.strings import (
    isdigit as isdigit,
)
from pycxx.runtime.strings import (
    isgraph as isgraph,
)
from pycxx.runtime.strings import (
    islower as islower,
)
from pycxx.runtime.strings import (
    isprint as isprint,
)
from pycxx.runtime.strings import (
    ispunct as ispunct,
)
from pycxx.runtime.strings import (
    isspace as isspace,
)
from pycxx.runtime.strings import (
    isupper as isupper,
)
from pycxx.runtime.strings import (
    isxdigit as isxdigit,
)
from pycxx.runtime.strings import (
    npos as npos,
)
from pycxx.runtime.strings import (
    pointer_diff as pointer_diff,
)
from pycxx.runtime.strings import (
    pointer_moved as pointer_moved,
)
from pycxx.runtime.strings import (
    pointer_order as pointer_order,
)
from pycxx.runtime.strings import (
    put_char as put_char,
)
from pycxx.runtime.strings import (
    resize as resize,
)
from pycxx.runtime.strings import (
    rfind as rfind,
)
from pycxx.runtime.strings import (
    same_pointer as same_pointer,
)
from pycxx.runtime.strings import (
    std_member as std_member,
)
from pycxx.runtime.strings import (
    stod as stod,
)
from pycxx.runtime.strings import (
    stoi as stoi,
)
from pycxx.runtime.strings import (
    strcasecmp as strcasecmp,
)
from pycxx.runtime.strings import (
    strchr as strchr,
)
from pycxx.runtime.strings import (
    strcmp as strcmp,
)
from pycxx.runtime.strings import (
    strlen as strlen,
)
from pycxx.runtime.strings import (
    strncmp as strncmp,
)
from pycxx.runtime.strings import (
    strrchr as strrchr,
)
from pycxx.runtime.strings import (
    strstr as strstr,
)
from pycxx.runtime.strings import (
    substr as substr,
)
from pycxx.runtime.strings import (
    text_into as text_into,
)
from pycxx.runtime.strings import (
    to_string as to_string,
)
from pycxx.runtime.strings import (
    tolower as tolower,
)
from pycxx.runtime.strings import (
    toupper as toupper,
)
from pycxx.runtime.strings import (
    transformed as transformed,
)
from pycxx.runtime.strings import (
    with_char as with_char,
)

__all__ = [
    "atof",
    "atoi",
    "atol",
    "char_at",
    "char_pointer",
    "cstr",
    "find",
    "find_first_not_of",
    "find_first_of",
    "find_last_not_of",
    "find_last_of",
    "isalnum",
    "isalpha",
    "isblank",
    "iscntrl",
    "isdigit",
    "isgraph",
    "islower",
    "isprint",
    "ispunct",
    "isspace",
    "isupper",
    "isxdigit",
    "npos",
    "pointer_diff",
    "pointer_moved",
    "pointer_order",
    "same_pointer",
    "put_char",
    "resize",
    "rfind",
    "std_member",
    "stod",
    "stoi",
    "strcasecmp",
    "strchr",
    "strcmp",
    "strlen",
    "strncmp",
    "strrchr",
    "strstr",
    "substr",
    "text_into",
    "to_string",
    "tolower",
    "toupper",
    "transformed",
    "with_char",
]

import sys as _sys

_sys.modules[__name__] = _engine
