"""``TGraphSmooth``: R's ``approx``, ``ksmooth``, ``lowess`` and ``supsmu``, as ROOT has them.

The implementation lives in the standalone :mod:`pymaths.interp` project; this module re-exports its
public names and aliases itself to :mod:`pymaths.interp.smooth`.
"""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymaths.interp.smooth import (
    TIES as TIES,
)
from pymaths.interp.smooth import (
    added as added,
)
from pymaths.interp.smooth import (
    approx1 as approx1,
)
from pymaths.interp.smooth import (
    collapse_ties as collapse_ties,
)
from pymaths.interp.smooth import (
    ksmooth as ksmooth,
)
from pymaths.interp.smooth import (
    lowess as lowess,
)
from pymaths.interp.smooth import (
    lowest as lowest,
)
from pymaths.interp.smooth import (
    spread as spread,
)

__all__ = ["TIES", "added", "approx1", "collapse_ties", "ksmooth", "lowess", "lowest", "spread"]

_sys.modules[__name__] = _importlib.import_module("pymaths.interp.smooth")
