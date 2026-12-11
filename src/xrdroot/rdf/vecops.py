"""Compatibility alias to standalone ``pyrdf.engine.vecops``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.vecops import (
    All as All,
)
from pyrdf.engine.vecops import (
    Any as Any,
)
from pyrdf.engine.vecops import (
    ArgMax as ArgMax,
)
from pyrdf.engine.vecops import (
    ArgMin as ArgMin,
)
from pyrdf.engine.vecops import (
    Argsort as Argsort,
)
from pyrdf.engine.vecops import (
    Combinations as Combinations,
)
from pyrdf.engine.vecops import (
    Concatenate as Concatenate,
)
from pyrdf.engine.vecops import (
    DeltaPhi as DeltaPhi,
)
from pyrdf.engine.vecops import (
    DeltaR as DeltaR,
)
from pyrdf.engine.vecops import (
    DeltaR2 as DeltaR2,
)
from pyrdf.engine.vecops import (
    Dot as Dot,
)
from pyrdf.engine.vecops import (
    Drop as Drop,
)
from pyrdf.engine.vecops import (
    Enumerate as Enumerate,
)
from pyrdf.engine.vecops import (
    Intersect as Intersect,
)
from pyrdf.engine.vecops import (
    InvariantMass as InvariantMass,
)
from pyrdf.engine.vecops import (
    InvariantMasses as InvariantMasses,
)
from pyrdf.engine.vecops import (
    Map as Map,
)
from pyrdf.engine.vecops import (
    Max as Max,
)
from pyrdf.engine.vecops import (
    Mean as Mean,
)
from pyrdf.engine.vecops import (
    Min as Min,
)
from pyrdf.engine.vecops import (
    Nonzero as Nonzero,
)
from pyrdf.engine.vecops import (
    Product as Product,
)
from pyrdf.engine.vecops import (
    Range as Range,
)
from pyrdf.engine.vecops import (
    Reverse as Reverse,
)
from pyrdf.engine.vecops import (
    Size as Size,
)
from pyrdf.engine.vecops import (
    Sort as Sort,
)
from pyrdf.engine.vecops import (
    StableArgsort as StableArgsort,
)
from pyrdf.engine.vecops import (
    StdDev as StdDev,
)
from pyrdf.engine.vecops import (
    Sum as Sum,
)
from pyrdf.engine.vecops import (
    Take as Take,
)
from pyrdf.engine.vecops import (
    Var as Var,
)
from pyrdf.engine.vecops import (
    Where as Where,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = [
    "All",
    "Any",
    "ArgMax",
    "ArgMin",
    "Argsort",
    "Combinations",
    "Concatenate",
    "DeltaPhi",
    "DeltaR",
    "DeltaR2",
    "Dot",
    "Drop",
    "Enumerate",
    "Intersect",
    "InvariantMass",
    "InvariantMasses",
    "Map",
    "Max",
    "Mean",
    "Min",
    "Nonzero",
    "Product",
    "Range",
    "Reverse",
    "Size",
    "Sort",
    "StableArgsort",
    "StdDev",
    "Sum",
    "Take",
    "Var",
    "Where",
]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.vecops")
