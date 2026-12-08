"""The C preprocessor, run over a program before a word of C++ is read.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.preprocessor import (
    MAXIMUM_DEPTH as MAXIMUM_DEPTH,
)
from pycxx.preprocessor import (
    PREDEFINED as PREDEFINED,
)
from pycxx.preprocessor import (
    Macro as Macro,
)
from pycxx.preprocessor import (
    Path as Path,
)
from pycxx.preprocessor import (
    Prelude as Prelude,
)
from pycxx.preprocessor import (
    Preprocessor as Preprocessor,
)
from pycxx.preprocessor import (
    Refusal as Refusal,
)
from pycxx.preprocessor import (
    Token as Token,
)
from pycxx.preprocessor import (
    Where as Where,
)
from pycxx.preprocessor import (
    _arguments as _arguments,
)
from pycxx.preprocessor import (
    _bind as _bind,
)
from pycxx.preprocessor import (
    _in_scope as _in_scope,
)
from pycxx.preprocessor import (
    _joined_arguments as _joined_arguments,
)
from pycxx.preprocessor import (
    _line as _line,
)
from pycxx.preprocessor import (
    _one as _one,
)
from pycxx.preprocessor import (
    _operand as _operand,
)
from pycxx.preprocessor import (
    _pasted as _pasted,
)
from pycxx.preprocessor import (
    _position as _position,
)
from pycxx.preprocessor import (
    _read as _read,
)
from pycxx.preprocessor import (
    _Section as _Section,
)
from pycxx.preprocessor import (
    _stringised as _stringised,
)
from pycxx.preprocessor import (
    _zero as _zero,
)
from pycxx.preprocessor import (
    active as active,
)
from pycxx.preprocessor import (
    deque as deque,
)
from pycxx.preprocessor import (
    evaluate as evaluate,
)
from pycxx.preprocessor import (
    preprocess as preprocess,
)
from pycxx.preprocessor import (
    stray as stray,
)
from pycxx.preprocessor import (
    tokenize as tokenize,
)

from pycxx import preprocessor as _engine

__all__ = [
    "MAXIMUM_DEPTH",
    "Macro",
    "PREDEFINED",
    "Path",
    "Prelude",
    "Preprocessor",
    "Refusal",
    "Token",
    "Where",
    "active",
    "deque",
    "evaluate",
    "preprocess",
    "stray",
    "tokenize",
]

import sys as _sys

_sys.modules[__name__] = _engine
