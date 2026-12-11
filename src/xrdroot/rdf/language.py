"""Compatibility alias to standalone ``pyrdf.engine.language``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.language import (
    TYPES as TYPES,
)
from pyrdf.engine.language import (
    Binary as Binary,
)
from pyrdf.engine.language import (
    Call as Call,
)
from pyrdf.engine.language import (
    Cast as Cast,
)
from pyrdf.engine.language import (
    Column as Column,
)
from pyrdf.engine.language import (
    Index as Index,
)
from pyrdf.engine.language import (
    Literal as Literal,
)
from pyrdf.engine.language import (
    Method as Method,
)
from pyrdf.engine.language import (
    Node as Node,
)
from pyrdf.engine.language import (
    Ternary as Ternary,
)
from pyrdf.engine.language import (
    Unary as Unary,
)
from pyrdf.engine.language import (
    columns_of as columns_of,
)
from pyrdf.engine.language import (
    parse as parse,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = [
    "Binary",
    "Call",
    "Cast",
    "Column",
    "Index",
    "Literal",
    "Method",
    "Node",
    "TYPES",
    "Ternary",
    "Unary",
    "columns_of",
    "parse",
]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.language")
