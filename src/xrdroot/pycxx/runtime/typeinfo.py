"""``typeid`` and ``std::type_info``: a type's identity, and the name the compiler mangles it to.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import typeinfo as _engine
from pycxx.runtime.typeinfo import (
    _INTERNED as _INTERNED,
)
from pycxx.runtime.typeinfo import (
    BUILTIN_WORDS as BUILTIN_WORDS,
)
from pycxx.runtime.typeinfo import (
    BUILTINS as BUILTINS,
)
from pycxx.runtime.typeinfo import (
    STRING_MANGLED as STRING_MANGLED,
)
from pycxx.runtime.typeinfo import (
    STRING_NAMES as STRING_NAMES,
)
from pycxx.runtime.typeinfo import (
    TOKEN as TOKEN,
)
from pycxx.runtime.typeinfo import (
    Type as Type,
)
from pycxx.runtime.typeinfo import (
    _arguments as _arguments,
)
from pycxx.runtime.typeinfo import (
    _base as _base,
)
from pycxx.runtime.typeinfo import (
    _base36 as _base36,
)
from pycxx.runtime.typeinfo import (
    _builtin as _builtin,
)
from pycxx.runtime.typeinfo import (
    _class_name as _class_name,
)
from pycxx.runtime.typeinfo import (
    _declarator as _declarator,
)
from pycxx.runtime.typeinfo import (
    _in_std as _in_std,
)
from pycxx.runtime.typeinfo import (
    _integer as _integer,
)
from pycxx.runtime.typeinfo import (
    _key as _key,
)
from pycxx.runtime.typeinfo import (
    _Mangler as _Mangler,
)
from pycxx.runtime.typeinfo import (
    _named as _named,
)
from pycxx.runtime.typeinfo import (
    _plain as _plain,
)
from pycxx.runtime.typeinfo import (
    _qualified as _qualified,
)
from pycxx.runtime.typeinfo import (
    _signed as _signed,
)
from pycxx.runtime.typeinfo import (
    _type as _type,
)
from pycxx.runtime.typeinfo import (
    _value_type as _value_type,
)
from pycxx.runtime.typeinfo import (
    bad_typeid as bad_typeid,
)
from pycxx.runtime.typeinfo import (
    mangle as mangle,
)
from pycxx.runtime.typeinfo import (
    type_info as type_info,
)
from pycxx.runtime.typeinfo import (
    typeid_dynamic as typeid_dynamic,
)
from pycxx.runtime.typeinfo import (
    typeid_of as typeid_of,
)

__all__ = [
    "BUILTINS",
    "BUILTIN_WORDS",
    "STRING_MANGLED",
    "STRING_NAMES",
    "TOKEN",
    "Type",
    "bad_typeid",
    "mangle",
    "type_info",
    "typeid_dynamic",
    "typeid_of",
]

import sys as _sys

_sys.modules[__name__] = _engine
