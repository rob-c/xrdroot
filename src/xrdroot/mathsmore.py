"""``xrdroot.mathsmore``: the layer ROOT puts in ``libMathMore`` - what GSL adds to MathCore.

MathMore's functions are the `pymaths` project's (`pymaths.special`): the elliptic integrals, the
exponential integral, zeta and Lambert's W, computed from their definitions and checked against
ROOT's numbers.

Every name is read off the project's module and assigned here, so the object a caller
here had is the object the project has; the alias at the end makes them one module.
"""

from __future__ import annotations

from pymaths import special as _engine
from pymaths.special import (
    _NODES as _NODES,
)
from pymaths.special import (
    _WEIGHTS as _WEIGHTS,
)
from pymaths.special import (
    EULER as EULER,
)
from pymaths.special import (
    PANELS as PANELS,
)
from pymaths.special import (
    _agm as _agm,
)
from pymaths.special import (
    _ei_asymptotic as _ei_asymptotic,
)
from pymaths.special import (
    _ei_series as _ei_series,
)
from pymaths.special import (
    _quadrature as _quadrature,
)
from pymaths.special import (
    _zeta_corrections as _zeta_corrections,
)
from pymaths.special import (
    _zeta_sum as _zeta_sum,
)
from pymaths.special import (
    comp_ellint_1 as comp_ellint_1,
)
from pymaths.special import (
    comp_ellint_2 as comp_ellint_2,
)
from pymaths.special import (
    ellint_1 as ellint_1,
)
from pymaths.special import (
    ellint_2 as ellint_2,
)
from pymaths.special import (
    expint as expint,
)
from pymaths.special import (
    lambert_W0 as lambert_W0,
)
from pymaths.special import (
    riemann_zeta as riemann_zeta,
)

__all__ = [
    "EULER",
    "PANELS",
    "comp_ellint_1",
    "comp_ellint_2",
    "ellint_1",
    "ellint_2",
    "expint",
    "lambert_W0",
    "riemann_zeta",
]

import sys as _sys

_sys.modules[__name__] = _engine
