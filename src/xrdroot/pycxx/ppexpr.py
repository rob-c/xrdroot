"""The integer arithmetic of ``#if``: what the condition of a conditional section is worth.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.ppexpr import (
    LEVELS as LEVELS,
)
from pycxx.ppexpr import (
    UNARY as UNARY,
)
from pycxx.ppexpr import (
    Refusal as Refusal,
)
from pycxx.ppexpr import (
    Token as Token,
)
from pycxx.ppexpr import (
    Where as Where,
)
from pycxx.ppexpr import (
    _atom as _atom,
)
from pycxx.ppexpr import (
    _binary as _binary,
)
from pycxx.ppexpr import (
    _conditional as _conditional,
)
from pycxx.ppexpr import (
    _divide as _divide,
)
from pycxx.ppexpr import (
    _Reader as _Reader,
)
from pycxx.ppexpr import (
    _rest as _rest,
)
from pycxx.ppexpr import (
    _unary as _unary,
)
from pycxx.ppexpr import (
    evaluate as evaluate,
)
from pycxx.ppexpr import (
    number as number,
)
from pycxx.ppexpr import (
    unescape as unescape,
)

from pycxx import ppexpr as _engine

__all__ = [
    "LEVELS",
    "Refusal",
    "Token",
    "UNARY",
    "Where",
    "evaluate",
    "number",
    "unescape",
]

import sys as _sys

_sys.modules[__name__] = _engine
