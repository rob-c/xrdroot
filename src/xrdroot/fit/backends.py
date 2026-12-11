"""Compatibility alias to standalone ``pyfit.fit.backends``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.backends import (
    FAMILIES as FAMILIES,
)
from pyfit.fit.backends import (
    installed as installed,
)
from pyfit.fit.backends import (
    missing as missing,
)
from pyfit.fit.backends import (
    require as require,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['FAMILIES', 'installed', 'missing', 'require']

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.backends")
