"""C strings and ``std::string`` as Python ``str``, with C's functions over them.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import strings as _engine
from pycxx.std.strings import (
    CharBuffer as CharBuffer,
)
from pycxx.std.strings import (
    _compare as _compare,
)
from pycxx.std.strings import (
    _first as _first,
)
from pycxx.std.strings import (
    _last as _last,
)
from pycxx.std.strings import (
    _leading as _leading,
)
from pycxx.std.strings import (
    _same as _same,
)
from pycxx.std.strings import (
    atof as atof,
)
from pycxx.std.strings import (
    atoi as atoi,
)
from pycxx.std.strings import (
    atol as atol,
)
from pycxx.std.strings import (
    char_at as char_at,
)
from pycxx.std.strings import (
    char_pointer as char_pointer,
)
from pycxx.std.strings import (
    cstr as cstr,
)
from pycxx.std.strings import (
    find as find,
)
from pycxx.std.strings import (
    find_first_not_of as find_first_not_of,
)
from pycxx.std.strings import (
    find_first_of as find_first_of,
)
from pycxx.std.strings import (
    find_last_not_of as find_last_not_of,
)
from pycxx.std.strings import (
    find_last_of as find_last_of,
)
from pycxx.std.strings import (
    isalnum as isalnum,
)
from pycxx.std.strings import (
    isalpha as isalpha,
)
from pycxx.std.strings import (
    isblank as isblank,
)
from pycxx.std.strings import (
    iscntrl as iscntrl,
)
from pycxx.std.strings import (
    isdigit as isdigit,
)
from pycxx.std.strings import (
    isgraph as isgraph,
)
from pycxx.std.strings import (
    islower as islower,
)
from pycxx.std.strings import (
    isprint as isprint,
)
from pycxx.std.strings import (
    ispunct as ispunct,
)
from pycxx.std.strings import (
    isspace as isspace,
)
from pycxx.std.strings import (
    isupper as isupper,
)
from pycxx.std.strings import (
    isxdigit as isxdigit,
)
from pycxx.std.strings import (
    npos as npos,
)
from pycxx.std.strings import (
    pointer_diff as pointer_diff,
)
from pycxx.std.strings import (
    pointer_moved as pointer_moved,
)
from pycxx.std.strings import (
    pointer_order as pointer_order,
)
from pycxx.std.strings import (
    put_char as put_char,
)
from pycxx.std.strings import (
    resize as resize,
)
from pycxx.std.strings import (
    rfind as rfind,
)
from pycxx.std.strings import (
    same_pointer as same_pointer,
)
from pycxx.std.strings import (
    std_member as std_member,
)
from pycxx.std.strings import (
    stod as stod,
)
from pycxx.std.strings import (
    stoi as stoi,
)
from pycxx.std.strings import (
    strcasecmp as strcasecmp,
)
from pycxx.std.strings import (
    strchr as strchr,
)
from pycxx.std.strings import (
    strcmp as strcmp,
)
from pycxx.std.strings import (
    strlen as strlen,
)
from pycxx.std.strings import (
    strncmp as strncmp,
)
from pycxx.std.strings import (
    strrchr as strrchr,
)
from pycxx.std.strings import (
    strstr as strstr,
)
from pycxx.std.strings import (
    substr as substr,
)
from pycxx.std.strings import (
    text_into as text_into,
)
from pycxx.std.strings import (
    to_string as to_string,
)
from pycxx.std.strings import (
    tolower as tolower,
)
from pycxx.std.strings import (
    toupper as toupper,
)
from pycxx.std.strings import (
    transformed as transformed,
)
from pycxx.std.strings import (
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


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
