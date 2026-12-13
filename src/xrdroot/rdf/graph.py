"""Compatibility alias to standalone ``pyrdf.engine.graph``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.graph import (
    Availability as Availability,
)
from pyrdf.engine.graph import ByEntry as ByEntry
from pyrdf.engine.graph import (
    Defined as Defined,
)
from pyrdf.engine.graph import (
    Definition as Definition,
)
from pyrdf.engine.graph import (
    EntryColumn as EntryColumn,
)
from pyrdf.engine.graph import (
    Filter as Filter,
)
from pyrdf.engine.graph import (
    PerSample as PerSample,
)
from pyrdf.engine.graph import (
    Range as Range,
)
from pyrdf.engine.graph import (
    RawColumn as RawColumn,
)
from pyrdf.engine.graph import (
    Root as Root,
)
from pyrdf.engine.graph import (
    Selector as Selector,
)
from pyrdf.engine.graph import (
    SlotColumn as SlotColumn,
)
from pyrdf.engine.graph import (
    SourceColumn as SourceColumn,
)
from pyrdf.engine.graph import (
    Varied as Varied,
)
from pyrdf.engine.graph import (
    chain_of as chain_of,
)
from pyrdf.engine.graph import (
    plain as plain,
)
from pyrdf.engine.graph import (
    read_by as read_by,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = [
    "ByEntry",
    "Availability",
    "Defined",
    "Definition",
    "EntryColumn",
    "Filter",
    "PerSample",
    "Range",
    "RawColumn",
    "Root",
    "Selector",
    "SlotColumn",
    "SourceColumn",
    "Varied",
    "chain_of",
    "plain",
    "read_by",
]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.graph")
