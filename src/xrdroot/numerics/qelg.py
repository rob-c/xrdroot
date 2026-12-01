"""Wynn's epsilon algorithm: :mod:`pyquaf.qelg`, the sequence of totals extrapolated.

``gsl_sum_levin_u``'s table: each new total of a converging sequence, and the
extrapolated value and error the algorithm reads off the last diagonal.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.kronrod import (  # re-exported as itself, from where it is defined
    DBL_EPSILON as DBL_EPSILON,
)
from pyquaf.qelg import (  # re-exported as itself, from where it is defined
    DBL_MAX as DBL_MAX,
)
from pyquaf.qelg import (
    Table as Table,
)
from pyquaf.qelg import (
    _near as _near,
)

__all__ = [
    "DBL_EPSILON",
    "DBL_MAX",
    "Table",
]
