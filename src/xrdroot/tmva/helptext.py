"""Compatibility alias to standalone ``pytmva.helptext``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.helptext import (
    HELP as HELP,
)
from pytmva.helptext import (
    print_help as print_help,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["HELP", "print_help"]

_sys.modules[__name__] = _importlib.import_module("pytmva.helptext")
