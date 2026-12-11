"""Compatibility alias to standalone ``pyfit.function.sampling``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.sampling import (
    Table as Table,
)
from pyfit.function.sampling import (
    draw as draw,
)
from pyfit.function.sampling import (
    invert as invert,
)
from pyfit.function.sampling import (
    table as table,
)
from pyfit.function.sampling import (
    use_default_rng as use_default_rng,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['Table', 'draw', 'invert', 'table', 'use_default_rng']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.sampling")
