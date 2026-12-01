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

from pyquaf.kronrod import (  # re-exported as itself, from where it is defined
    DBL_EPSILON as DBL_EPSILON,
    DBL_MIN as DBL_MIN,
    qk21 as qk21,
)
from pyquaf.qags import (  # re-exported as itself, from where it is defined
    Answer as Answer,
    EDIVERGE as EDIVERGE,
    EFAILED as EFAILED,
    EMAXITER as EMAXITER,
    EROUND as EROUND,
    ESING as ESING,
    SUCCESS as SUCCESS,
    _State as _State,
    _bisect as _bisect,
    _checked as _checked,
    _count_rounding as _count_rounding,
    _epsilon as _epsilon,
    _extrapolated as _extrapolated,
    _finish as _finish,
    _first as _first,
    _loop as _loop,
    _rounded as _rounded,
    _status as _status,
    _step as _step,
    _too_small as _too_small,
    qags as qags,
)
from pyquaf.qelg import (  # re-exported as itself, from where it is defined
    DBL_MAX as DBL_MAX,
    Table as Table,
)
from pyquaf.workspace import (  # re-exported as itself, from where it is defined
    Workspace as Workspace,
)

__all__ = [
    "Answer",
    "DBL_EPSILON",
    "DBL_MAX",
    "DBL_MIN",
    "EDIVERGE",
    "EFAILED",
    "EMAXITER",
    "EROUND",
    "ESING",
    "SUCCESS",
    "Table",
    "Workspace",
    "qags",
    "qk21",
]
