"""Gauss-Kronrod rules: :mod:`pyquaf.kronrod`, and QUADPACK's error rescaling.

One rule over ``[a, b]``: the Kronrod estimate, its error from the embedded
Gauss rule scaled as QUADPACK scales it, the integral of ``|f|`` and of
``|f - mean|``, evaluated in QUADPACK's order so the rounding is GSL's.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.kronrod import (  # re-exported as itself, from where it is defined
    DBL_EPSILON as DBL_EPSILON,
    DBL_MIN as DBL_MIN,
    Rule as Rule,
    WG21 as WG21,
    WGK21 as WGK21,
    XGK21 as XGK21,
    _Sums as _Sums,
    _asc as _asc,
    qk as qk,
    qk21 as qk21,
    rescale_error as rescale_error,
)

__all__ = [
    "DBL_EPSILON",
    "DBL_MIN",
    "Rule",
    "WG21",
    "WGK21",
    "XGK21",
    "qk",
    "qk21",
    "rescale_error",
]
