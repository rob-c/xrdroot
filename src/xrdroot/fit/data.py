"""Compatibility alias to standalone ``pyfit.fit.data``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.data import (
    ASYM_ERROR as ASYM_ERROR,
)
from pyfit.fit.data import (
    COORD_ERROR as COORD_ERROR,
)
from pyfit.fit.data import (
    NO_ERROR as NO_ERROR,
)
from pyfit.fit.data import (
    VALUE_ERROR as VALUE_ERROR,
)
from pyfit.fit.data import (
    DataOptions as DataOptions,
)
from pyfit.fit.data import (
    FitData as FitData,
)
from pyfit.fit.data import (
    from_graph2d as from_graph2d,
)
from pyfit.fit.data import (
    from_graphs as from_graphs,
)
from pyfit.fit.data import (
    from_histogram as from_histogram,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = [
    "DataOptions",
    "FitData",
    "NO_ERROR",
    "VALUE_ERROR",
    "from_graph2d",
    "from_graphs",
    "from_histogram",
]

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.data")
