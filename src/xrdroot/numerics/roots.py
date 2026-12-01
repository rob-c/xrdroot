"""GSL's Brent root solver: :mod:`pyquaf.roots`.

The bisection, secant and inverse quadratic interpolation that Brent published,
on a bracket whose two ends disagree in sign, to ``epsabs + epsrel |x|``.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.kronrod import (  # re-exported as itself, from where it is defined
    DBL_EPSILON as DBL_EPSILON,
)
from pyquaf.minimize1d import (  # re-exported as itself, from where it is defined
    _Brent as _Brent,
)
from pyquaf.qags import (  # re-exported as itself, from where it is defined
    _step as _step,
)
from pyquaf.roots import (  # re-exported as itself, from where it is defined
    _call as _call,
)
from pyquaf.roots import (
    _converged as _converged,
)
from pyquaf.roots import (
    _interpolated as _interpolated,
)
from pyquaf.roots import (
    _ordered as _ordered,
)
from pyquaf.roots import (
    _same_sign as _same_sign,
)
from pyquaf.roots import (
    brent_root as brent_root,
)

__all__ = [
    "DBL_EPSILON",
    "brent_root",
]
