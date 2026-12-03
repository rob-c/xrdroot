"""One program, from C++ text to Python text: preprocess, parse, look over, emit.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from importlib import import_module as _import_module

_engine = _import_module("pycxx.translation")
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    Dialect as Dialect,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    Path as Path,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    Program as Program,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    Translation as Translation,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    Translator as Translator,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    active as active,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    dataclass as dataclass,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    field as field,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    parse as parse,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    preprocess as preprocess,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    translation as translation,
)
from pycxx.translation import (  # noqa: E402 - after the engine is bound
    using as using,
)

__all__ = [
    "Dialect",
    "Path",
    "Program",
    "Translation",
    "Translator",
    "active",
    "dataclass",
    "field",
    "parse",
    "preprocess",
    "translation",
    "using",
]

import sys as _sys  # noqa: E402 - after the engine is bound

_sys.modules[__name__] = _engine
