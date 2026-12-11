"""Compatibility alias to standalone ``pyrdf.engine.frame``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.frame import (
    DisableImplicitMT as DisableImplicitMT,
)
from pyrdf.engine.frame import (
    EnableImplicitMT as EnableImplicitMT,
)
from pyrdf.engine.frame import (
    GetThreadPoolSize as GetThreadPoolSize,
)
from pyrdf.engine.frame import (
    IsImplicitMTEnabled as IsImplicitMTEnabled,
)
from pyrdf.engine.frame import (
    RDataFrame as RDataFrame,
)
from pyrdf.engine.frame import (
    Result as Result,
)
from pyrdf.engine.frame import (
    RNode as RNode,
)
from pyrdf.engine.frame import (
    RunGraphs as RunGraphs,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = [
    "DisableImplicitMT",
    "EnableImplicitMT",
    "GetThreadPoolSize",
    "IsImplicitMTEnabled",
    "RDataFrame",
    "RNode",
    "Result",
    "RunGraphs",
]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.frame")
