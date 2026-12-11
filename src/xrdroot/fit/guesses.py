"""Compatibility alias to standalone ``pyfit.fit.guesses``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.guesses import (
    initial as initial,
)
from pyfit.fit.guesses import (
    peak_seed_2d as peak_seed_2d,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['initial', 'peak_seed_2d']

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.guesses")
