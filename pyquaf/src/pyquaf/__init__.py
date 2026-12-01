"""Quadrature, root finding and one-dimensional minimisation, as QUADPACK and GSL do them.

Adaptive integration with an honest error estimate is harder to find in Python
than it should be. SciPy's ``quad`` gives you the value, an error and a flag, and
nothing else; what this has is the whole of ``gsl_integration_qags`` - the
twentyone-point Gauss-Kronrod rule (:mod:`pyquaf.kronrod`), the bisection of the
worst interval (:mod:`pyquaf.workspace`), and Wynn's epsilon algorithm over the
sequence of totals (:mod:`pyquaf.qelg`) - ported from GSL's C a statement at a
time, so the answer is GSL's answer and the error is GSL's estimate, and the
subintervals it bisected are there to be looked at.

    >>> import pyquaf
    >>> value, error, status = pyquaf.integrate(lambda x: x * x, 0.0, 1.0)
    >>> value, error                                              # doctest: +SKIP

Also here: Brent's root solver, which needs a bracket whose ends the function
disagrees on; a finder for the case where all you have is a range and a grid of
points to scan; and a one-dimensional Brent minimiser, as a function and as the
small object a caller with state to keep wants.

The names are the algorithms' own - ``qags``, ``qk21``, the epsilon *table*,
``brent_root`` - because that is what these methods are called in the
literature and in every implementation a reader will compare against.
"""

from __future__ import annotations

from .kronrod import DBL_EPSILON, DBL_MIN, Rule, qk21, rescale_error
from .minimize1d import BrentMinimizer, minim_brent, minim_step
from .qags import EDIVERGE, EFAILED, EMAXITER, EROUND, ESING, SUCCESS, Answer, qags
from .qelg import DBL_MAX, Table
from .rootfinder import FoundRoot, NotFound, root_by_scan
from .roots import brent_root
from .workspace import Workspace

__all__ = [
    "DBL_EPSILON",
    "DBL_MAX",
    "DBL_MIN",
    "EDIVERGE",
    "EFAILED",
    "EMAXITER",
    "EROUND",
    "ESING",
    "SUCCESS",
    "Answer",
    "BrentMinimizer",
    "FoundRoot",
    "NotFound",
    "Rule",
    "Table",
    "Workspace",
    "brent_root",
    "integrate",
    "minim_brent",
    "minim_step",
    "qags",
    "qk21",
    "rescale_error",
    "root_by_scan",
]

#: The tolerance an integral is asked for when the caller does not say: relative,
#: on the estimate itself, at the level GSL's documentation works its examples to.
DEFAULT_EPSREL = 1e-10


def integrate(
    f: object,
    a: float,
    b: float,
    epsabs: float = 0.0,
    epsrel: float = DEFAULT_EPSREL,
    limit: int = 1000,
) -> Answer:
    """The integral of ``f`` over ``[a, b]``, its estimated absolute error, and the status.

        >>> value, error, status = integrate(lambda x: 1.0 / (1.0 + x * x), 0.0, 1.0)

    ``epsabs`` and ``epsrel`` are asked for together: the integral stops when the
    error estimate is within ``max(epsabs, epsrel * |value|)``. A tolerance that
    cannot be reached - no absolute one and a relative one below fifty times the
    double's epsilon - is refused rather than looped on. ``limit`` bounds the
    number of subintervals, and a status of :data:`EMAXITER` says it was reached.
    """
    return qags(f, a, b, epsabs, epsrel, limit)  # type: ignore[arg-type]
