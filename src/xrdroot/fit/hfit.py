"""Compatibility alias to standalone ``pyfit.fit.hfit``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.hfit import (
    derivatives as derivatives,
)
from pyfit.fit.hfit import (
    fit_object as fit_object,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ["derivatives", "fit_object"]

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.hfit")
