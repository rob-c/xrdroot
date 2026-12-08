"""Translations kept on disk, so a program run again is not translated again.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.cache import (
    ENVIRONMENT as ENVIRONMENT,
)
from pycxx.cache import (
    Dialect as Dialect,
)
from pycxx.cache import (
    Path as Path,
)
from pycxx.cache import (
    Translation as Translation,
)
from pycxx.cache import (
    _hash as _hash,
)
from pycxx.cache import (
    _included_hash as _included_hash,
)
from pycxx.cache import (
    _placed as _placed,
)
from pycxx.cache import (
    _translator_digest as _translator_digest,
)
from pycxx.cache import (
    active as active,
)
from pycxx.cache import (
    directory as directory,
)
from pycxx.cache import (
    key as key,
)
from pycxx.cache import (
    load as load,
)
from pycxx.cache import (
    lru_cache as lru_cache,
)
from pycxx.cache import (
    save as save,
)

from pycxx import cache as _engine

__all__ = [
    "Dialect",
    "ENVIRONMENT",
    "Path",
    "Translation",
    "active",
    "directory",
    "key",
    "load",
    "lru_cache",
    "save",
]

import sys as _sys

_sys.modules[__name__] = _engine
