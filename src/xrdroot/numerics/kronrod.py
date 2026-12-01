"""Gauss-Kronrod rules: :mod:`pyquaf.kronrod`, and QUADPACK's error rescaling.

One rule over ``[a, b]``: the Kronrod estimate, its error from the embedded
Gauss rule scaled as QUADPACK scales it, the integral of ``|f|`` and of
``|f - mean|``, evaluated in QUADPACK's order so the rounding is GSL's.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.kronrod import (  # noqa: F401 - every name the engine module has
    DBL_EPSILON,
    DBL_MIN,
    Rule,
    WG21,
    WGK21,
    XGK21,
    _Sums,
    _asc,
    qk,
    qk21,
    rescale_error,
)
from pyquaf.kronrod import __all__ as _names

__all__ = list(_names)
