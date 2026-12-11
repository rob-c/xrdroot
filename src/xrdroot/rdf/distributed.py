"""Compatibility alias to standalone ``pyrdf.engine.distributed``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.distributed import (
    Partial as Partial,
)
from pyrdf.engine.distributed import (
    Window as Window,
)
from pyrdf.engine.distributed import (
    clusters_and_entries as clusters_and_entries,
)
from pyrdf.engine.distributed import (
    mergeable as mergeable,
)
from pyrdf.engine.distributed import (
    partial_of as partial_of,
)
from pyrdf.engine.distributed import (
    point_at as point_at,
)
from pyrdf.engine.distributed import (
    point_empty_at as point_empty_at,
)
from pyrdf.engine.distributed import (
    rebook as rebook,
)
from pyrdf.engine.distributed import (
    run as run,
)
from pyrdf.engine.distributed import (
    source_of as source_of,
)
from pyrdf.engine.distributed import (
    trigger as trigger,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = [
    "Partial",
    "Window",
    "clusters_and_entries",
    "mergeable",
    "partial_of",
    "point_at",
    "point_empty_at",
    "rebook",
    "run",
    "source_of",
    "trigger",
]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.distributed")
