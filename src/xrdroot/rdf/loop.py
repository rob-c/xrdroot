"""Compatibility alias to standalone ``pyrdf.engine.loop``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.loop import (
    Batch as Batch,
)
from pyrdf.engine.loop import (
    Plan as Plan,
)
from pyrdf.engine.loop import (
    accumulate as accumulate,
)
from pyrdf.engine.loop import (
    column_of as column_of,
)
from pyrdf.engine.loop import (
    execute as execute,
)
from pyrdf.engine.loop import (
    run_task as run_task,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Batch", "Plan", "accumulate", "column_of", "execute", "run_task"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.loop")
