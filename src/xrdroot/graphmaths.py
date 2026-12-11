"""Compatibility alias to standalone ``pyfit.graphmaths``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.graphmaths import (
    error_y as error_y,
)
from pyfit.graphmaths import (
    evaluate as evaluate,
)
from pyfit.graphmaths import (
    integral as integral,
)
from pyfit.graphmaths import (
    layer_sum as layer_sum,
)
from pyfit.graphmaths import (
    mean as mean,
)
from pyfit.graphmaths import (
    rms as rms,
)
from pyfit.graphmaths import (
    sort as sort,
)

from . import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['error_y', 'evaluate', 'integral', 'mean', 'rms', 'sort']

_sys.modules[__name__] = _importlib.import_module("pyfit.graphmaths")
