"""Compatibility alias to standalone ``pytmva.rulefitting``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.rulefitting import (
    Path as Path,
)
from pytmva.rulefitting import (
    fit_path as fit_path,
)
from pytmva.rulefitting import (
    scan_tau as scan_tau,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Path", "fit_path", "scan_tau"]

_sys.modules[__name__] = _importlib.import_module("pytmva.rulefitting")
