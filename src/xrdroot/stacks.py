"""Compatibility alias to standalone ``pyfit.stacks``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.stacks import (
    COLLECTIONS as COLLECTIONS,
)
from pyfit.stacks import (
    MultiGraph as MultiGraph,
)
from pyfit.stacks import (
    Stack as Stack,
)

from . import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['COLLECTIONS', 'MultiGraph', 'Stack']

_sys.modules[__name__] = _importlib.import_module("pyfit.stacks")
