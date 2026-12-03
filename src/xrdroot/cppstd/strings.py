"""C strings and ``std::string`` as Python ``str``, with C's functions over them.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import strings as _engine
from pycppstd.strings import (
    CharBuffer as CharBuffer,
)
from pycppstd.strings import (
    _compare as _compare,
)
from pycppstd.strings import (
    _first as _first,
)
from pycppstd.strings import (
    _last as _last,
)
from pycppstd.strings import (
    _leading as _leading,
)
from pycppstd.strings import (
    _same as _same,
)
from pycppstd.strings import (
    atof as atof,
)
from pycppstd.strings import (
    atoi as atoi,
)
from pycppstd.strings import (
    atol as atol,
)
from pycppstd.strings import (
    char_at as char_at,
)
from pycppstd.strings import (
    char_pointer as char_pointer,
)
from pycppstd.strings import (
    cstr as cstr,
)
from pycppstd.strings import (
    find as find,
)
from pycppstd.strings import (
    find_first_not_of as find_first_not_of,
)
from pycppstd.strings import (
    find_first_of as find_first_of,
)
from pycppstd.strings import (
    find_last_not_of as find_last_not_of,
)
from pycppstd.strings import (
    find_last_of as find_last_of,
)
from pycppstd.strings import (
    npos as npos,
)
from pycppstd.strings import (
    pointer_diff as pointer_diff,
)
from pycppstd.strings import (
    put_char as put_char,
)
from pycppstd.strings import (
    resize as resize,
)
from pycppstd.strings import (
    rfind as rfind,
)
from pycppstd.strings import (
    std_member as std_member,
)
from pycppstd.strings import (
    stod as stod,
)
from pycppstd.strings import (
    stoi as stoi,
)
from pycppstd.strings import (
    strcasecmp as strcasecmp,
)
from pycppstd.strings import (
    strchr as strchr,
)
from pycppstd.strings import (
    strcmp as strcmp,
)
from pycppstd.strings import (
    strlen as strlen,
)
from pycppstd.strings import (
    strncmp as strncmp,
)
from pycppstd.strings import (
    strrchr as strrchr,
)
from pycppstd.strings import (
    strstr as strstr,
)
from pycppstd.strings import (
    substr as substr,
)
from pycppstd.strings import (
    text_into as text_into,
)
from pycppstd.strings import (
    to_string as to_string,
)
from pycppstd.strings import (
    tolower as tolower,
)
from pycppstd.strings import (
    toupper as toupper,
)
from pycppstd.strings import (
    transformed as transformed,
)
from pycppstd.strings import (
    with_char as with_char,
)

__all__ = [
    "CharBuffer",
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
    "npos",
    "pointer_diff",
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


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
