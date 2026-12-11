"""Compatibility alias to standalone ``pyrdf.engine.models``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.models import (
    is_model as is_model,
)
from pyrdf.engine.models import (
    many_axes as many_axes,
)
from pyrdf.engine.models import (
    model_of as model_of,
)
from pyrdf.engine.models import (
    unranged as unranged,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["is_model", "many_axes", "model_of", "unranged"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.models")
