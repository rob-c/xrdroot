"""Compatibility alias to standalone ``pyrdf.engine.variations``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.variations import (
    NOMINAL as NOMINAL,
)
from pyrdf.engine.variations import (
    ResultMap as ResultMap,
)
from pyrdf.engine.variations import (
    Universe as Universe,
)
from pyrdf.engine.variations import (
    Variation as Variation,
)
from pyrdf.engine.variations import (
    keys_of as keys_of,
)
from pyrdf.engine.variations import (
    reaching as reaching,
)
from pyrdf.engine.variations import (
    variations_for as variations_for,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["NOMINAL", "ResultMap", "Universe", "Variation", "keys_of", "reaching", "variations_for"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.variations")
