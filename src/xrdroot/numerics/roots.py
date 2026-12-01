"""GSL's Brent root solver: :mod:`pyquaf.roots`.

The bisection, secant and inverse quadratic interpolation that Brent published,
on a bracket whose two ends disagree in sign, to ``epsabs + epsrel |x|``.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.roots import (  # noqa: F401 - every name the engine module has
    DBL_EPSILON,
    _Brent,
    _call,
    _converged,
    _interpolated,
    _ordered,
    _same_sign,
    _step,
    brent_root,
)
from pyquaf.roots import __all__ as _names

__all__ = list(_names)
