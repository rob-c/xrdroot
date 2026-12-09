"""Primitive storage descriptions backed by standalone ``pyrootfile.rootarrays``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.rootarrays import ARRAYS

__all__ = ["ARRAYS"]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.rootarrays")
