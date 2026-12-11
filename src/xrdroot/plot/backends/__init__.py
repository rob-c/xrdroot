"""Compatibility alias to standalone ``pymultiplot.backends``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.backends import (
    BACKENDS as BACKENDS,
)
from pymultiplot.backends import (
    backend as backend,
)
from pymultiplot.backends import (
    current as current,
)
from pymultiplot.backends import (
    get_backend as get_backend,
)
from pymultiplot.backends import (
    remember as remember,
)
from pymultiplot.backends import (
    set_backend as set_backend,
)

from .. import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["BACKENDS", "backend", "current", "get_backend", "remember", "set_backend"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.backends")
