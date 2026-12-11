"""Compatibility alias to standalone ``pymultiplot.attributes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.attributes import (
    FRAME_WORDS as FRAME_WORDS,
)
from pymultiplot.attributes import (
    LOOK_WORDS as LOOK_WORDS,
)
from pymultiplot.attributes import (
    MARKERS as MARKERS,
)
from pymultiplot.attributes import (
    found as found,
)
from pymultiplot.attributes import (
    frame as frame,
)
from pymultiplot.attributes import (
    look as look,
)
from pymultiplot.attributes import (
    restyled as restyled,
)
from pymultiplot.attributes import (
    split_style as split_style,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = [
    "FRAME_WORDS",
    "LOOK_WORDS",
    "MARKERS",
    "found",
    "frame",
    "look",
    "restyled",
    "split_style",
]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.attributes")
