"""C's ``<cstdio>`` files, and ``<cstdlib>``'s ``rand``, as a translation calls them, from

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import cstdio as _engine
from pycxx.runtime.cstdio import (
    EOF as EOF,
)
from pycxx.runtime.cstdio import (
    FILE as FILE,
)
from pycxx.runtime.cstdio import (
    RAND_MAX as RAND_MAX,
)
from pycxx.runtime.cstdio import (
    SEEK_CUR as SEEK_CUR,
)
from pycxx.runtime.cstdio import (
    SEEK_END as SEEK_END,
)
from pycxx.runtime.cstdio import (
    SEEK_SET as SEEK_SET,
)
from pycxx.runtime.cstdio import (
    fclose as fclose,
)
from pycxx.runtime.cstdio import (
    feof as feof,
)
from pycxx.runtime.cstdio import (
    fflush as fflush,
)
from pycxx.runtime.cstdio import (
    fgetc as fgetc,
)
from pycxx.runtime.cstdio import (
    fgets as fgets,
)
from pycxx.runtime.cstdio import (
    fopen as fopen,
)
from pycxx.runtime.cstdio import (
    fputs as fputs,
)
from pycxx.runtime.cstdio import (
    fread as fread,
)
from pycxx.runtime.cstdio import (
    fseek as fseek,
)
from pycxx.runtime.cstdio import (
    ftell as ftell,
)
from pycxx.runtime.cstdio import (
    fwrite as fwrite,
)
from pycxx.runtime.cstdio import (
    getenv as getenv,
)
from pycxx.runtime.cstdio import (
    rand as rand,
)
from pycxx.runtime.cstdio import (
    remove as remove,
)
from pycxx.runtime.cstdio import (
    rename as rename,
)
from pycxx.runtime.cstdio import (
    rewind as rewind,
)
from pycxx.runtime.cstdio import (
    srand as srand,
)
from pycxx.runtime.cstdio import (
    sscanf as sscanf,
)
from pycxx.runtime.cstdio import (
    standard as standard,
)
from pycxx.runtime.cstdio import (
    written_after as written_after,
)

__all__ = [
    "EOF",
    "FILE",
    "RAND_MAX",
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
    "getenv",
    "rand",
    "remove",
    "rename",
    "rewind",
    "srand",
    "sscanf",
    "standard",
    "written_after",
]

import sys as _sys

_sys.modules[__name__] = _engine
