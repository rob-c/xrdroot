"""Wynn's epsilon algorithm: :mod:`pyquaf.qelg`, the sequence of totals extrapolated.

``gsl_sum_levin_u``'s table: each new total of a converging sequence, and the
extrapolated value and error the algorithm reads off the last diagonal.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.qelg import (  # noqa: F401 - every name the engine module has
    DBL_EPSILON,
    DBL_MAX,
    Table,
    _near,
)
from pyquaf.qelg import __all__ as _names

__all__ = list(_names)
