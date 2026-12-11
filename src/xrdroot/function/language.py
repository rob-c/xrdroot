"""Compatibility alias to standalone ``pyfit.function.language``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.language import (
    VARIABLES as VARIABLES,
)
from pyfit.function.language import (
    Token as Token,
)
from pyfit.function.language import (
    parse as parse,
)
from pyfit.function.language import (
    tokenize as tokenize,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['Token', 'VARIABLES', 'parse', 'tokenize']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.language")
