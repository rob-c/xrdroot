"""Running translated C++: a program from its entry point, a source's declarations, a line.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.execute import (
    DECLARED as DECLARED,
)
from pycxx.execute import (
    FORMATTERS as FORMATTERS,
)
from pycxx.execute import (
    MODULE as MODULE,
)
from pycxx.execute import (
    Dialect as Dialect,
)
from pycxx.execute import (
    MacroError as MacroError,
)
from pycxx.execute import (
    Path as Path,
)
from pycxx.execute import (
    Refusal as Refusal,
)
from pycxx.execute import (
    Translation as Translation,
)
from pycxx.execute import (
    Where as Where,
)
from pycxx.execute import (
    _declare as _declare,
)
from pycxx.execute import (
    _loaded as _loaded,
)
from pycxx.execute import (
    _main as _main,
)
from pycxx.execute import (
    _needs_arguments as _needs_arguments,
)
from pycxx.execute import (
    _own_main as _own_main,
)
from pycxx.execute import (
    _reset_streams as _reset_streams,
)
from pycxx.execute import (
    _started as _started,
)
from pycxx.execute import (
    _starting as _starting,
)
from pycxx.execute import (
    _valued as _valued,
)
from pycxx.execute import (
    active as active,
)
from pycxx.execute import (
    cerr as cerr,
)
from pycxx.execute import (
    clog as clog,
)
from pycxx.execute import (
    contextmanager as contextmanager,
)
from pycxx.execute import (
    cout as cout,
)
from pycxx.execute import (
    entry as entry,
)
from pycxx.execute import (
    label as label,
)
from pycxx.execute import (
    located as located,
)
from pycxx.execute import (
    nullcontext as nullcontext,
)
from pycxx.execute import (
    ostream as ostream,
)
from pycxx.execute import (
    placed as placed,
)
from pycxx.execute import (
    run_line as run_line,
)
from pycxx.execute import (
    run_program as run_program,
)
from pycxx.execute import (
    run_source as run_source,
)
from pycxx.execute import (
    translated as translated,
)
from pycxx.execute import (
    translation as translation,
)

from pycxx import execute as _engine

__all__ = [
    "DECLARED",
    "Dialect",
    "FORMATTERS",
    "MODULE",
    "MacroError",
    "Path",
    "Refusal",
    "Translation",
    "Where",
    "active",
    "cerr",
    "clog",
    "contextmanager",
    "cout",
    "entry",
    "label",
    "located",
    "nullcontext",
    "ostream",
    "placed",
    "run_line",
    "run_program",
    "run_source",
    "translated",
    "translation",
]

import sys as _sys

_sys.modules[__name__] = _engine
