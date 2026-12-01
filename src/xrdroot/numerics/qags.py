"""``gsl_integration_qags``: :mod:`pyquaf.qags`, adaptive integration with extrapolation.

QUADPACK's ``dqagse`` as GSL has it: the 21-point rule over the whole range, then the
interval with the largest error bisected again and again, the sequence of totals
extrapolated by Wynn's epsilon algorithm when the small intervals are what is left,
until the error is within ``max(epsabs, epsrel |I|)`` - every test and every sum in
GSL's order, so the result is GSL's.

Every name the engine module has is here, the constants and the private helpers
included: the split moved the code and not the addresses.
"""

from __future__ import annotations

from pyquaf.qags import (  # noqa: F401 - every name the engine module has
    Answer,
    DBL_EPSILON,
    DBL_MAX,
    DBL_MIN,
    EDIVERGE,
    EFAILED,
    EMAXITER,
    EROUND,
    ESING,
    SUCCESS,
    Table,
    Workspace,
    _State,
    _bisect,
    _checked,
    _count_rounding,
    _epsilon,
    _extrapolated,
    _finish,
    _first,
    _loop,
    _rounded,
    _status,
    _step,
    _too_small,
    qags,
    qk21,
)
from pyquaf.qags import __all__ as _names

__all__ = list(_names)
