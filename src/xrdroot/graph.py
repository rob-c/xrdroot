"""Compatibility alias to standalone ``pyfit.graph``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.graph import (
    GRAPHS as GRAPHS,
)
from pyfit.graph import (
    TEXT_ORDERS as TEXT_ORDERS,
)
from pyfit.graph import (
    Graph as Graph,
)
from pyfit.graph import (
    _core as _core,
)
from pyfit.graph import (
    read_text as read_text,
)
from pyfit.graph import (
    text_delimiter as text_delimiter,
)
from pyfit.graph import (
    text_lines as text_lines,
)

from . import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['GRAPHS', 'Graph', 'TEXT_ORDERS', 'read_text', 'text_delimiter', 'text_lines']

_sys.modules[__name__] = _importlib.import_module("pyfit.graph")
