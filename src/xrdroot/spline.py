"""ROOT's splines - the coefficients each knot carries - and a spline fitted to binned data.

The implementation lives in the standalone :mod:`pyinterp` project; this module re-exports its
public names and aliases itself to :mod:`pyinterp.spline` so callers share one module object.
"""

from __future__ import annotations

import sys as _sys

from pyinterp import spline as _engine
from pyinterp.spline import (
    CUBIC as CUBIC,
)
from pyinterp.spline import (
    QUINTIC as QUINTIC,
)
from pyinterp.spline import (
    CubicKnot as CubicKnot,
)
from pyinterp.spline import (
    Knot as Knot,
)
from pyinterp.spline import (
    QuinticKnot as QuinticKnot,
)
from pyinterp.spline import (
    Spline as Spline,
)
from pyinterp.spline import (
    SplineFit as SplineFit,
)
from pyinterp.spline import (
    design_matrix as design_matrix,
)
from pyinterp.spline import (
    evenly_spread as evenly_spread,
)
from pyinterp.spline import (
    fit_spline as fit_spline,
)
from pyinterp.spline import (
    knot_positions as knot_positions,
)
from pyinterp.spline import (
    save_text as save_text,
)

__all__ = [
    "CUBIC",
    "QUINTIC",
    "CubicKnot",
    "Knot",
    "QuinticKnot",
    "Spline",
    "SplineFit",
    "design_matrix",
    "evenly_spread",
    "fit_spline",
    "knot_positions",
    "save_text",
]

_sys.modules[__name__] = _engine
