"""Compatibility alias to standalone ``pyrdf.engine.asked``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.asked import asked as asked
from pyrdf.engine.asked import city_hash as city_hash
from pyrdf.engine.asked import hash_order as hash_order

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["asked", "city_hash", "hash_order"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.asked")
