"""Compatibility alias to standalone ``pyrdf.engine.sources``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.sources import (
    NTUPLES as NTUPLES,
)
from pyrdf.engine.sources import (
    Empty as Empty,
)
from pyrdf.engine.sources import (
    Joined as Joined,
)
from pyrdf.engine.sources import (
    SampleInfo as SampleInfo,
)
from pyrdf.engine.sources import (
    Source as Source,
)
from pyrdf.engine.sources import (
    Table as Table,
)
from pyrdf.engine.sources import (
    column_type as column_type,
)
from pyrdf.engine.sources import (
    field_of as field_of,
)
from pyrdf.engine.sources import (
    holds_ntuple as holds_ntuple,
)
from pyrdf.engine.sources import (
    is_size as is_size,
)
from pyrdf.engine.sources import (
    open_named as open_named,
)
from pyrdf.engine.sources import (
    size_type as size_type,
)
from pyrdf.engine.sources import (
    wrap as wrap,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Empty", "Joined", "NTUPLES", "SampleInfo", "Source", "Table", "column_type",
           "field_of", "holds_ntuple", "is_size", "open_named", "size_type", "wrap"]  # fmt: skip

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.sources")
