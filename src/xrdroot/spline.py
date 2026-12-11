"""ROOT's splines - the coefficients each knot carries - and a spline fitted to binned data.

The implementation lives in the standalone :mod:`pymaths.interp` project; this module re-exports its
public names and aliases itself to :mod:`pymaths.interp.spline` so callers share one module object.
"""

from __future__ import annotations

import sys as _sys

from pymaths.interp import spline as _engine
from pymaths.interp.spline import (
    CUBIC as CUBIC,
)
from pymaths.interp.spline import (
    QUINTIC as QUINTIC,
)
from pymaths.interp.spline import (
    CubicKnot as CubicKnot,
)
from pymaths.interp.spline import (
    Knot as Knot,
)
from pymaths.interp.spline import (
    QuinticKnot as QuinticKnot,
)
from pymaths.interp.spline import (
    Spline as Spline,
)
from pymaths.interp.spline import (
    SplineFit as SplineFit,
)
from pymaths.interp.spline import (
    design_matrix as design_matrix,
)
from pymaths.interp.spline import (
    evenly_spread as evenly_spread,
)
from pymaths.interp.spline import (
    fit_spline as fit_spline,
)
from pymaths.interp.spline import (
    knot_positions as knot_positions,
)
from pymaths.interp.spline import (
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
