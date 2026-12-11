"""Compatibility alias to standalone ``pyrdf.engine.actions``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.actions import (
    Action as Action,
)
from pyrdf.engine.actions import (
    Aggregate as Aggregate,
)
from pyrdf.engine.actions import (
    AsNumpy as AsNumpy,
)
from pyrdf.engine.actions import (
    AutoHisto as AutoHisto,
)
from pyrdf.engine.actions import (
    Count as Count,
)
from pyrdf.engine.actions import (
    DisplayAction as DisplayAction,
)
from pyrdf.engine.actions import (
    Extreme as Extreme,
)
from pyrdf.engine.actions import (
    FillObject as FillObject,
)
from pyrdf.engine.actions import (
    Foreach as Foreach,
)
from pyrdf.engine.actions import (
    GraphAction as GraphAction,
)
from pyrdf.engine.actions import (
    GraphAsymmErrors as GraphAsymmErrors,
)
from pyrdf.engine.actions import (
    Histo as Histo,
)
from pyrdf.engine.actions import (
    HistoND as HistoND,
)
from pyrdf.engine.actions import (
    Mean as Mean,
)
from pyrdf.engine.actions import (
    Reduce as Reduce,
)
from pyrdf.engine.actions import (
    Report as Report,
)
from pyrdf.engine.actions import (
    Stats as Stats,
)
from pyrdf.engine.actions import (
    StdDev as StdDev,
)
from pyrdf.engine.actions import (
    Sum as Sum,
)
from pyrdf.engine.actions import (
    Take as Take,
)
from pyrdf.engine.actions import (
    Unvariable as Unvariable,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = [
    "Action",
    "Aggregate",
    "AsNumpy",
    "AutoHisto",
    "Count",
    "DisplayAction",
    "Extreme",
    "FillObject",
    "Foreach",
    "GraphAction",
    "GraphAsymmErrors",
    "Histo",
    "HistoND",
    "Mean",
    "Reduce",
    "Report",
    "Stats",
    "StdDev",
    "Sum",
    "Take",
    "Unvariable",
]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.actions")
