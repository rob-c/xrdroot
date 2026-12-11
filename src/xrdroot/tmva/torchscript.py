"""Compatibility alias to standalone ``pytmva.torchscript``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.torchscript import (
    available as available,
)
from pytmva.torchscript import (
    best_checkpoint as best_checkpoint,
)
from pytmva.torchscript import (
    load as load,
)
from pytmva.torchscript import (
    loader as loader,
)
from pytmva.torchscript import (
    module as module,
)
from pytmva.torchscript import (
    predictions as predictions,
)
from pytmva.torchscript import (
    save as save,
)
from pytmva.torchscript import (
    schedule as schedule,
)
from pytmva.torchscript import (
    user_code as user_code,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = [
    "available",
    "best_checkpoint",
    "load",
    "loader",
    "module",
    "predictions",
    "save",
    "schedule",
    "user_code",
]

_sys.modules[__name__] = _importlib.import_module("pytmva.torchscript")
