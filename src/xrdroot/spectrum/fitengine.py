"""Morhac's two fitting iterations - AWMI and Stiefel's - for any peak model.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyspectrum import fitengine as _engine
from pyspectrum.fitengine import (
    ALPHA_HALVING as ALPHA_HALVING,
)
from pyspectrum.fitengine import (
    ALPHA_OPTIMAL as ALPHA_OPTIMAL,
)
from pyspectrum.fitengine import (
    CHI_COUNTS as CHI_COUNTS,
)
from pyspectrum.fitengine import (
    CHI_FUNC_VALUES as CHI_FUNC_VALUES,
)
from pyspectrum.fitengine import (
    MAX_LIKELIHOOD as MAX_LIKELIHOOD,
)
from pyspectrum.fitengine import (
    REGUL_CYCLES as REGUL_CYCLES,
)
from pyspectrum.fitengine import (
    TAYLOR_SECOND as TAYLOR_SECOND,
)
from pyspectrum.fitengine import (
    FitSettings as FitSettings,
)
from pyspectrum.fitengine import (
    Fitted as Fitted,
)
from pyspectrum.fitengine import (
    Model as Model,
)
from pyspectrum.fitengine import (
    _better as _better,
)
from pyspectrum.fitengine import (
    _carried as _carried,
)
from pyspectrum.fitengine import (
    _chi_terms as _chi_terms,
)
from pyspectrum.fitengine import (
    _corrected as _corrected,
)
from pyspectrum.fitengine import (
    _error_sums as _error_sums,
)
from pyspectrum.fitengine import (
    _log_terms as _log_terms,
)
from pyspectrum.fitengine import (
    _moments as _moments,
)
from pyspectrum.fitengine import (
    _moved as _moved,
)
from pyspectrum.fitengine import (
    _normal_matrix as _normal_matrix,
)
from pyspectrum.fitengine import (
    _search as _search,
)
from pyspectrum.fitengine import (
    _State as _State,
)
from pyspectrum.fitengine import (
    _stepped as _stepped,
)
from pyspectrum.fitengine import (
    _taylor as _taylor,
)
from pyspectrum.fitengine import (
    _total as _total,
)
from pyspectrum.fitengine import (
    _totals as _totals,
)
from pyspectrum.fitengine import (
    awmi_gradient as awmi_gradient,
)
from pyspectrum.fitengine import (
    dataclass as dataclass,
)
from pyspectrum.fitengine import (
    field as field,
)
from pyspectrum.fitengine import (
    gradient_chi as gradient_chi,
)
from pyspectrum.fitengine import (
    ourpowl as ourpowl,
)
from pyspectrum.fitengine import (
    run as run,
)
from pyspectrum.fitengine import (
    step_chi as step_chi,
)
from pyspectrum.fitengine import (
    stiefel_gradient as stiefel_gradient,
)
from pyspectrum.fitengine import (
    stiefel_inversion as stiefel_inversion,
)
from pyspectrum.fitengine import (
    weights as weights,
)

__all__ = [
    "ALPHA_HALVING",
    "ALPHA_OPTIMAL",
    "CHI_COUNTS",
    "CHI_FUNC_VALUES",
    "FitSettings",
    "Fitted",
    "MAX_LIKELIHOOD",
    "Model",
    "REGUL_CYCLES",
    "TAYLOR_SECOND",
    "awmi_gradient",
    "dataclass",
    "field",
    "gradient_chi",
    "ourpowl",
    "run",
    "step_chi",
    "stiefel_gradient",
    "stiefel_inversion",
    "weights",
]

import sys as _sys

_sys.modules[__name__] = _engine
