"""Compatibility alias to standalone ``pyfit.function.nodes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.nodes import (
    ZERO as ZERO,
)
from pyfit.function.nodes import (
    Apply as Apply,
)
from pyfit.function.nodes import (
    Binary as Binary,
)
from pyfit.function.nodes import (
    Cond as Cond,
)
from pyfit.function.nodes import (
    Const as Const,
)
from pyfit.function.nodes import (
    Env as Env,
)
from pyfit.function.nodes import (
    Node as Node,
)
from pyfit.function.nodes import (
    Param as Param,
)
from pyfit.function.nodes import (
    Unary as Unary,
)
from pyfit.function.nodes import (
    Var as Var,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['Apply', 'Binary', 'Cond', 'Const', 'Env', 'Node', 'Param', 'Unary', 'Var', 'ZERO']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.nodes")
