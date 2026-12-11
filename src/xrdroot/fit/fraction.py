"""Fitting the fractions of Monte Carlo templates to a data histogram - ROOT's ``TFractionFitter``.

The Barlow-Beeston profile likelihood engine lives in :mod:`pyminuit.minuit2.cost.fraction`; this
wrapper wires xrdroot's C-library logarithm and fused multiply-add contraction for exact ROOT
parity, and provides :meth:`FractionFit.solve` over :func:`xrdroot.fit.minuit.minimize`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from pyminuit.minuit2.cost.fraction import (
    ERRORDEF as ERRORDEF,
)
from pyminuit.minuit2.cost.fraction import (
    NEWTON_STEP as NEWTON_STEP,
)
from pyminuit.minuit2.cost.fraction import (
    NEWTON_TURNS as NEWTON_TURNS,
)
from pyminuit.minuit2.cost.fraction import (
    SOLVED as SOLVED,
)
from pyminuit.minuit2.cost.fraction import (
    STEP as STEP,
)
from pyminuit.minuit2.cost.fraction import (
    STOPPED as STOPPED,
)
from pyminuit.minuit2.cost.fraction import (
    FractionCost,
    use_fma,
    use_log,
)
from pyminuit.minuit2.cost.fraction import (
    _ln as _ln,
)
from pyminuit.minuit2.cost.fraction import (
    _solved_bin as _solved_bin,
)

from ..cppstd.contraction import fmuladd as _fma
from ..random.libm import log as _clog
from .minuit import minimize, minuit_messages
from .result import FitResult

use_fma(_fma)
use_log(_clog)

__all__ = ["FractionFit"]


class FractionFit(FractionCost):
    """ROOT's ``TFractionFitter`` over :class:`pyminuit.minuit2.cost.FractionCost`."""

    __slots__ = ()

    def solve(self, *, errors: Any = None, limits: Sequence[Any] | None = None) -> FitResult:
        """Minuit on the profile likelihood from equal fractions, as ROOT's ``Fit`` does."""
        start = np.full(self.npar, 1.0 / self.npar)
        with minuit_messages():  # ROOT's own tests read Minuit2's warnings off this fit
            return minimize(
                self.objective,
                start,
                names=tuple(f"frac{par}" for par in range(self.npar)),
                errors=np.full(self.npar, STEP) if errors is None else errors,
                limits=limits,
                errordef=ERRORDEF,
            )
