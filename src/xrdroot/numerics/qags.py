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
)
from pyquaf.kronrod import (
    DBL_MIN as DBL_MIN,
)
from pyquaf.kronrod import (
    qk21 as qk21,
)
from pyquaf.qags import (
    EDIVERGE as EDIVERGE,
)
from pyquaf.qags import (
    EFAILED as EFAILED,
)
from pyquaf.qags import (
    EMAXITER as EMAXITER,
)
from pyquaf.qags import (
    EROUND as EROUND,
)
from pyquaf.qags import (
    ESING as ESING,
)
from pyquaf.qags import (
    SUCCESS as SUCCESS,
)
from pyquaf.qags import (  # re-exported as itself, from where it is defined
    Answer as Answer,
)
from pyquaf.qags import (
    _bisect as _bisect,
)
from pyquaf.qags import (
    _checked as _checked,
)
from pyquaf.qags import (
    _count_rounding as _count_rounding,
)
from pyquaf.qags import (
    _epsilon as _epsilon,
)
from pyquaf.qags import (
    _extrapolated as _extrapolated,
)
from pyquaf.qags import (
    _finish as _finish,
)
from pyquaf.qags import (
    _first as _first,
)
from pyquaf.qags import (
    _loop as _loop,
)
from pyquaf.qags import (
    _rounded as _rounded,
)
from pyquaf.qags import (
    _State as _State,
)
from pyquaf.qags import (
    _status as _status,
)
from pyquaf.qags import (
    _step as _step,
)
from pyquaf.qags import (
    _too_small as _too_small,
)
from pyquaf.qags import (
    qags as qags,
)
from pyquaf.qelg import (  # re-exported as itself, from where it is defined
    DBL_MAX as DBL_MAX,
)
from pyquaf.qelg import (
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
