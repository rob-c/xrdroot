"""Compatibility alias to standalone ``pytmva.pyapi``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.pyapi import (
    PyMethodBase as PyMethodBase,
)
from pytmva.pyapi import (
    Python_Executable as Python_Executable,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["PyMethodBase", "Python_Executable"]

_sys.modules[__name__] = _importlib.import_module("pytmva.pyapi")
