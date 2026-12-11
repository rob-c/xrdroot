"""Compatibility alias to standalone ``pymultiplot.candle``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.candle import HORIZONTAL as HORIZONTAL
from pymultiplot.candle import (
    PRESETS as PRESETS,
)
from pymultiplot.candle import (
    SETTINGS as SETTINGS,
)
from pymultiplot.candle import (
    Candle as Candle,
)
from pymultiplot.candle import (
    candle_of as candle_of,
)
from pymultiplot.candle import (
    parse_option as parse_option,
)
from pymultiplot.candle import (
    part as part,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["Candle", "PRESETS", "SETTINGS", "candle_of", "parse_option", "part"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.candle")
