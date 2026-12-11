"""Compatibility alias to standalone ``pytmva.kerasmodel``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.kerasmodel import (
    available as available,
)
from pytmva.kerasmodel import (
    checkpoint as checkpoint,
)
from pytmva.kerasmodel import (
    compiled as compiled,
)
from pytmva.kerasmodel import (
    early_stopping as early_stopping,
)
from pytmva.kerasmodel import (
    fit as fit,
)
from pytmva.kerasmodel import (
    learning_rate as learning_rate,
)
from pytmva.kerasmodel import (
    load as load,
)
from pytmva.kerasmodel import (
    memory_growth as memory_growth,
)
from pytmva.kerasmodel import (
    module as module,
)
from pytmva.kerasmodel import (
    predictions as predictions,
)
from pytmva.kerasmodel import (
    save as save,
)
from pytmva.kerasmodel import (
    schedule as schedule,
)
from pytmva.kerasmodel import (
    tensor_board as tensor_board,
)
from pytmva.kerasmodel import (
    threads as threads,
)
from pytmva.kerasmodel import (
    user_code as user_code,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = [
    "available",
    "checkpoint",
    "compiled",
    "early_stopping",
    "fit",
    "learning_rate",
    "load",
    "memory_growth",
    "module",
    "predictions",
    "save",
    "schedule",
    "tensor_board",
    "threads",
    "user_code",
]

_sys.modules[__name__] = _importlib.import_module("pytmva.kerasmodel")
