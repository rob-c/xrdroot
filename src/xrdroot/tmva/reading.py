"""Compatibility alias to standalone ``pytmva.reading``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.reading import (
    ClassCounts as ClassCounts,
)
from pytmva.reading import (
    TreeInput as TreeInput,
)
from pytmva.reading import (
    read_class as read_class,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["ClassCounts", "TreeInput", "read_class"]

_sys.modules[__name__] = _importlib.import_module("pytmva.reading")
