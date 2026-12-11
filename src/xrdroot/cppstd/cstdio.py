"""C's ``<cstdio>`` files: ``fopen`` and ``fclose``, ``fwrite``, ``fread``, ``fgets``,

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import cstdio as _engine
from pycxx.std.cstdio import (
    EOF as EOF,
)
from pycxx.std.cstdio import (
    FILE as FILE,
)
from pycxx.std.cstdio import (
    SEEK_CUR as SEEK_CUR,
)
from pycxx.std.cstdio import (
    SEEK_END as SEEK_END,
)
from pycxx.std.cstdio import (
    SEEK_SET as SEEK_SET,
)
from pycxx.std.cstdio import (
    _bytes as _bytes,
)
from pycxx.std.cstdio import (
    _mode as _mode,
)
from pycxx.std.cstdio import (
    fclose as fclose,
)
from pycxx.std.cstdio import (
    feof as feof,
)
from pycxx.std.cstdio import (
    fflush as fflush,
)
from pycxx.std.cstdio import (
    fgetc as fgetc,
)
from pycxx.std.cstdio import (
    fgets as fgets,
)
from pycxx.std.cstdio import (
    fopen as fopen,
)
from pycxx.std.cstdio import (
    fputs as fputs,
)
from pycxx.std.cstdio import (
    fread as fread,
)
from pycxx.std.cstdio import (
    fseek as fseek,
)
from pycxx.std.cstdio import (
    ftell as ftell,
)
from pycxx.std.cstdio import (
    fwrite as fwrite,
)
from pycxx.std.cstdio import (
    rewind as rewind,
)
from pycxx.std.cstdio import (
    sscanf as sscanf,
)
from pycxx.std.cstdio import (
    standard as standard,
)
from pycxx.std.cstdio import (
    text_into as text_into,
)
from pycxx.std.cstdio import (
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
