"""C's ``<cstdio>`` files: ``fopen`` and ``fclose``, ``fwrite``, ``fread``, ``fgets``,

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import cstdio as _engine
from pycppstd.cstdio import (
    EOF as EOF,
)
from pycppstd.cstdio import (
    FILE as FILE,
)
from pycppstd.cstdio import (
    SEEK_CUR as SEEK_CUR,
)
from pycppstd.cstdio import (
    SEEK_END as SEEK_END,
)
from pycppstd.cstdio import (
    SEEK_SET as SEEK_SET,
)
from pycppstd.cstdio import (
    _bytes as _bytes,
)
from pycppstd.cstdio import (
    _mode as _mode,
)
from pycppstd.cstdio import (
    fclose as fclose,
)
from pycppstd.cstdio import (
    feof as feof,
)
from pycppstd.cstdio import (
    fflush as fflush,
)
from pycppstd.cstdio import (
    fgetc as fgetc,
)
from pycppstd.cstdio import (
    fgets as fgets,
)
from pycppstd.cstdio import (
    fopen as fopen,
)
from pycppstd.cstdio import (
    fputs as fputs,
)
from pycppstd.cstdio import (
    fread as fread,
)
from pycppstd.cstdio import (
    fseek as fseek,
)
from pycppstd.cstdio import (
    ftell as ftell,
)
from pycppstd.cstdio import (
    fwrite as fwrite,
)
from pycppstd.cstdio import (
    rewind as rewind,
)
from pycppstd.cstdio import (
    sscanf as sscanf,
)
from pycppstd.cstdio import (
    standard as standard,
)
from pycppstd.cstdio import (
    text_into as text_into,
)
from pycppstd.cstdio import (
    written_after as written_after,
)

__all__ = [
    "EOF",
    "FILE",
    "SEEK_CUR",
    "SEEK_END",
    "SEEK_SET",
    "fclose",
    "feof",
    "fflush",
    "fgetc",
    "fgets",
    "fopen",
    "fputs",
    "fread",
    "fseek",
    "ftell",
    "fwrite",
    "rewind",
    "sscanf",
    "standard",
    "text_into",
    "written_after",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
