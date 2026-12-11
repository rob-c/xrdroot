"""Compatibility alias to standalone ``pyrdf.engine.expression``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.expression import Evaluator as Evaluator
from pyrdf.engine.expression import (
    Expression as Expression,
)
from pyrdf.engine.expression import (
    Scope as Scope,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Expression", "Scope"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.expression")
