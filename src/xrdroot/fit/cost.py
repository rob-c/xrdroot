"""What a fit minimises: ``FitUtil``'s chi-squares and Poisson likelihood, term for term.

The implementation lives in :mod:`pyminuit.minuit2.cost.binned`; this module wires xrdroot's quiet
arithmetic guard and aliases itself to the engine module.
"""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyminuit.minuit2.cost.binned import (
    GAUSS_NODES as GAUSS_NODES,
)
from pyminuit.minuit2.cost.binned import (
    GAUSS_WEIGHTS as GAUSS_WEIGHTS,
)
from pyminuit.minuit2.cost.binned import (
    TINY as TINY,
)
from pyminuit.minuit2.cost.binned import (
    Array as Array,
)
from pyminuit.minuit2.cost.binned import (
    Cost as Cost,
)
from pyminuit.minuit2.cost.binned import (
    Predictor as Predictor,
)
from pyminuit.minuit2.cost.binned import (
    chi2 as chi2,
)
from pyminuit.minuit2.cost.binned import (
    effective_chi2 as effective_chi2,
)
from pyminuit.minuit2.cost.binned import (
    eval_log as eval_log,
)
from pyminuit.minuit2.cost.binned import (
    poisson as poisson,
)
from pyminuit.minuit2.cost.binned import (
    use_quiet as _use_quiet,
)

from ..function.numeric import arithmetic_quiet

_use_quiet(arithmetic_quiet)

__all__ = ["Predictor", "chi2", "effective_chi2", "poisson", "eval_log"]

_sys.modules[__name__] = _importlib.import_module("pyminuit.minuit2.cost.binned")
