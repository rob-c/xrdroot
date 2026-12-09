"""``TGraphSmooth``: R's ``approx``, ``ksmooth``, ``lowess`` and ``supsmu``, as ROOT has them.

The implementation lives in the standalone :mod:`pyinterp` project; this module re-exports its
public names and aliases itself to :mod:`pyinterp.smooth`.
"""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyinterp.smooth import (
    TIES as TIES,
)
from pyinterp.smooth import (
    added as added,
)
from pyinterp.smooth import (
    approx1 as approx1,
)
from pyinterp.smooth import (
    collapse_ties as collapse_ties,
)
from pyinterp.smooth import (
    ksmooth as ksmooth,
)
from pyinterp.smooth import (
    lowess as lowess,
)
from pyinterp.smooth import (
    lowest as lowest,
)
from pyinterp.smooth import (
    spread as spread,
)

__all__ = ["TIES", "added", "approx1", "collapse_ties", "ksmooth", "lowess", "lowest", "spread"]

_sys.modules[__name__] = _importlib.import_module("pyinterp.smooth")
