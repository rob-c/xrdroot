"""Compatibility alias to standalone ``pytmva.ranking``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.ranking import (
    print_ranking as print_ranking,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["print_ranking"]

_sys.modules[__name__] = _importlib.import_module("pytmva.ranking")
