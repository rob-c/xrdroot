"""Compatibility alias to standalone ``pytmva.tools``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.tools import (
    Tools as Tools,
)
from pytmva.tools import (
    gConfig as gConfig,
)
from pytmva.tools import (
    gTools as gTools,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Tools", "gConfig", "gTools"]

_sys.modules[__name__] = _importlib.import_module("pytmva.tools")
