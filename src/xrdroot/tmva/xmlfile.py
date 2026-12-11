"""Compatibility alias to standalone ``pytmva.xmlfile``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.xmlfile import (
    Node as Node,
)
from pytmva.xmlfile import (
    child as child,
)
from pytmva.xmlfile import (
    children as children,
)
from pytmva.xmlfile import (
    floats as floats,
)
from pytmva.xmlfile import (
    load as load,
)
from pytmva.xmlfile import (
    number as number,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Node", "child", "children", "floats", "load", "number"]

_sys.modules[__name__] = _importlib.import_module("pytmva.xmlfile")
