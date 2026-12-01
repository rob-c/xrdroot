"""Minuit, as ``ROOT::Math::Minimizer`` drives it: through iminuit, which is Minuit2.

ROOT's default minimiser is Minuit2's MIGRAD, and iminuit is the same C++,
so a fit here takes the steps a fit in ROOT takes when it is set up the
same way. This is where it is set up the same way: ROOT's tolerance of
0.01 - MIGRAD stops at an estimated distance to the minimum of
``0.002 * tolerance * errordef`` - strategy 1, one call to MIGRAD and no
SIMPLEX first, HESSE afterwards only when asked for, and ``Minuit2Minimizer
::ExamineMinimum``'s status codes.

iminuit is an optional dependency, ``pip install xrdroot[fit]``: a fit that
is linear in its parameters is solved exactly without it, and everything
else asks for it by name.
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import numpy as np

from ..function.numeric import quiet_arithmetic
from .result import FitResult

__all__ = ["contour", "core", "iminuit", "minimize", "minuit_messages"]

#: ``MinimizerOptions::DefaultTolerance``.
TOLERANCE = 0.01
#: ``MinimizerOptions::DefaultStrategy``.
STRATEGY = 1
#: ``FitConfig``'s first step for a parameter: 30% of its value, or 0.3 for a value of zero.
STEP_FRACTION = 0.3
#: A line of Minuit2's own output as iminuit writes it: ``W DavidonErrorUpdator delgam < 0``.
MNPRINT = re.compile(r"^W (\S+) (.*)$")


def iminuit() -> Any:
    """The minimiser module this fit runs on: :mod:`pyminuit`, xrdroot's own pure-Python Minuit.

    It answers ``iminuit``'s interface - ``Minuit``, ``Minuit.migrad``, ``errordef``... - so the
    fits below are written once, but nothing is installed for it: ``pyminuit`` ships with
    xrdroot, and its numbers are pinned to ROOT 6.40's own ``TMinuit`` and Minuit2.
    """
    import pyminuit as module

    return module


def core() -> Any:
    """Minuit2's own classes - ``MnMigrad``, ``MnMinos``, ``MnUserParameterState`` - as
    :mod:`pyminuit.core` binds them, for code that drives Minuit2 the way ROOT's
    ``ROOT::Minuit2`` API does."""
    iminuit()
    import pyminuit.core as module

    return module


def default_steps(values: Any) -> np.ndarray[Any, Any]:
    """``FitConfig::SetParamsSettings``' step sizes: 30% of each value, 0.3 for a zero."""
    values = np.asarray(values, dtype=np.float64)
    return np.where(values == 0, STEP_FRACTION, STEP_FRACTION * np.abs(values))


def _status(fmin: Any) -> int:
    """``Minuit2Minimizer::ExamineMinimum``: the last of its checks that fails wins."""
    status = 0 if fmin.has_posdef_covar else 5
    for failed, code in (
        (fmin.has_made_posdef_covar, 1),
        (fmin.hesse_failed, 2),
        (fmin.is_above_max_edm, 3),
        (fmin.has_reached_call_limit, 4),
    ):
        if failed:
            status = code
    return 6 if status == 0 and not fmin.is_valid else status


def _limits(limits: Sequence[Any] | None, npar: int) -> list[tuple[float, float]]:
    """One ``(low, high)`` per parameter, infinite for none, as iminuit takes them."""
    found = [(-np.inf, np.inf)] * npar
    for index, pair in enumerate(limits or ()):
        if pair is not None:
            found[index] = (float(pair[0]), float(pair[1]))
    return found


def _configured(
    fcn: Callable[[Any], float], x0: Any, names: Sequence[str], options: dict[str, Any]
) -> Any:
    module = iminuit()
    minuit = module.Minuit(fcn, np.asarray(x0, dtype=np.float64), name=tuple(names))
    minuit.errordef = options["errordef"]
    minuit.tol = options["tolerance"]
    minuit.strategy = options["strategy"]
    # No print level is set here: Minuit2 is quiet at the level a session starts in, and
    # :func:`minuit_messages` is what raises it and puts it back around a fit that wants
    # Minuit2's own warnings.
    npar = len(names)
    errors = options["errors"]
    minuit.errors = default_steps(x0) if errors is None else np.asarray(errors, dtype=np.float64)
    minuit.limits = _limits(options["limits"], npar)
    minuit.fixed = [bool(flag) for flag in (options["fixed"] or [False] * npar)]
    return minuit


@contextlib.contextmanager
def minuit_messages() -> Iterator[None]:
    """Minuit2's own diagnostics, as the lines ROOT prints them, while the fit inside runs.

    Minuit2 says what it thinks of a minimisation - that the covariance it built was
    not positive definite, that the line search got nowhere - through ``MnPrint``,
    and ROOT hands those to its message system: ``Warning in <Minuit2>: <text>`` on
    standard error, which ROOT's own tests check for. iminuit prints them on
    standard output as ``W <where> <text>`` instead, so they are collected here and
    written as ROOT writes them, ``where`` and all: ROOT's message is Minuit2's, which
    names the class that made it. Minuit2's warnings are level 1, its trace of the
    minimisation level 2, which is not asked for.
    """
    printer = core().MnPrint
    level = printer.global_level
    collected = io.StringIO()
    printer.global_level = max(int(level), 1)
    try:
        with contextlib.redirect_stdout(collected):
            yield
    finally:
        printer.global_level = level
    for line in collected.getvalue().splitlines():
        found = MNPRINT.match(line)
        if found is None:  # not one of Minuit2's own, which the level above does not print
            sys.stdout.write(line + "\n")
        else:
            sys.stderr.write(f"Warning in <Minuit2>: {found[1]} {found[2]}\n")


def minimize(
    fcn: Callable[[Any], float],
    x0: Any,
    *,
    names: Sequence[str] | None = None,
    errors: Any = None,
    limits: Sequence[Any] | None = None,
    fixed: Sequence[bool] | None = None,
    errordef: float = 1.0,
    minos: bool = False,
    hesse: bool = False,
    improve: bool = False,
    tolerance: float = TOLERANCE,
    strategy: int = STRATEGY,
    ncall: int | None = None,
) -> FitResult:
    """Minimise ``fcn(params)`` from ``x0`` with MIGRAD, as ``ROOT::Math::Minimizer`` does.

        >>> r = minimize(lambda p: (p[0] - 1) ** 2 + (p[1] + 2) ** 2, [0, 0])  # doctest: +SKIP
        >>> r.parameters, r.errors                                            # doctest: +SKIP

    ``errors`` are the first step sizes - ROOT's 30% of each value unless
    given - ``limits`` a ``(low, high)`` or ``None`` per parameter,
    ``fixed`` a flag per parameter, and ``errordef`` 1 for a chi-square and
    0.5 for a negative log-likelihood. ``hesse`` runs HESSE after MIGRAD,
    ``minos`` MINOS for every free parameter, and ``improve`` - ROOT's
    option ``M`` - MIGRAD a second time from where the first stopped.
    ``ncall`` limits the calls each MIGRAD may make; Minuit2's own limit
    (``200 + 100 n + 5 n^2``) unless given.
    """
    npar = len(np.atleast_1d(x0))
    labels = tuple(names) if names is not None else tuple(f"p{i}" for i in range(npar))
    options = {
        "errordef": errordef,
        "tolerance": tolerance,
        "strategy": strategy,
        "errors": errors,
        "limits": limits,
        "fixed": fixed,
    }
    minuit = _configured(fcn, x0, labels, options)
    with quiet_arithmetic():
        minuit.migrad(ncall=ncall, iterate=1, use_simplex=False)
        if improve:
            minuit.migrad(ncall=ncall, iterate=1, use_simplex=False)
        calls = int(minuit.nfcn)
        if hesse or minos:
            minuit.hesse()
    return _result(minuit, labels, minos, calls)


def hessian(
    fcn: Callable[[Any], float],
    values: Any,
    *,
    names: Sequence[str],
    errors: Any,
    limits: Sequence[Any] | None,
    fixed: Sequence[bool] | None,
    errordef: float = 0.5,
) -> np.ndarray[Any, Any]:
    """``Minimizer::Hesse`` then ``GetHessianMatrix`` at ``values``: the inverse covariance.

    A fixed parameter's row and column are zero, as Minuit2 gives them.
    """
    options = {
        "errordef": errordef,
        "tolerance": TOLERANCE,
        "strategy": STRATEGY,
        "errors": errors,
        "limits": limits,
        "fixed": fixed,
    }
    minuit = _configured(fcn, values, names, options)
    minuit.hesse()
    covariance = np.array(minuit.covariance, dtype=np.float64)
    kept = [i for i, one in enumerate(minuit.fixed) if not one]
    found = np.zeros((len(names), len(names)))
    # pyminuit hands back Minuit2's own covariance, sized by the free parameters; a
    # matrix already the full size carries the fixed rows zeroed instead
    block = covariance if covariance.shape[0] == len(kept) else covariance[np.ix_(kept, kept)]
    found[np.ix_(kept, kept)] = np.linalg.inv(block)
    return found


def _minos(minuit: Any, labels: Sequence[str]) -> dict[str, tuple[float, float]]:
    """MINOS for every free parameter, where it succeeds, as ``Fitter`` keeps them."""
    found: dict[str, tuple[float, float]] = {}
    if not minuit.valid:
        return found
    minuit.minos()
    for label in labels:
        error = minuit.merrors.get(label)
        if error is not None and error.is_valid:
            found[label] = (float(error.lower), float(error.upper))
    return found


def _full_covariance(minuit: Any, labels: Sequence[str], fixed: Sequence[bool]) -> Any:
    """The covariance over every parameter, zero for a fixed one.

    ``Minuit.covariance`` is over the free parameters alone, so a fit holding one fixed
    answers with a smaller matrix; the result keeps a row and a column of zeros for it,
    which is the shape every reader of a fit's covariance expects.
    """
    whole = np.zeros((len(labels), len(labels)))
    if minuit.covariance is None:
        return whole
    given = np.asarray(minuit.covariance, dtype=np.float64)
    free = [index for index, flag in enumerate(fixed) if not flag]
    if given.size == len(free) ** 2:
        whole[np.ix_(free, free)] = given.reshape(len(free), len(free))
        return whole
    return given.reshape(len(labels), len(labels))


def _result(minuit: Any, labels: Sequence[str], minos: bool, calls: int) -> FitResult:
    """What the fit found; ``calls`` are MIGRAD's, as ROOT's ``NCalls`` counts them.

    HESSE and MINOS call the function too, but ROOT reports the calls of the
    minimisation alone - option ``E``'s fit says the same ``NCalls`` as one
    without it.
    """
    fixed = [bool(flag) for flag in minuit.fixed]
    found_minos = _minos(minuit, labels) if minos else {}
    covariance = _full_covariance(minuit, labels, fixed)
    errors = np.where(fixed, 0.0, np.asarray(minuit.errors, dtype=np.float64))
    limits = [np.isfinite(low) or np.isfinite(high) for low, high in minuit.limits]
    return FitResult(
        parameters=np.asarray(minuit.values, dtype=np.float64),
        errors=errors,
        covariance=covariance,
        names=labels,
        fcn=float(minuit.fval),
        edm=float(minuit.fmin.edm),
        nfev=calls,
        status=_status(minuit.fmin),
        valid=bool(minuit.valid),
        minos=found_minos,
        fixed=fixed,
        bounded=[flag and not fix for flag, fix in zip(limits, fixed, strict=False)],
    )


def contour(minuit: Any, ix: int, iy: int, npoints: int) -> list[Any] | None:
    """``Minuit2Minimizer::Contour``: MnContours at the minimum's own error level - ``None``,
    with Minuit2's error, for an invalid minimum or any number of points but ``npoints``.

    iminuit's ``mncontour`` scales the level by a confidence it is given,
    which ``Contour`` does not, so MnContours is run here as ROOT runs it.
    """
    from pyminuit.core import MnContours

    if not minuit.fmin.is_valid:
        sys.stderr.write("Error in <Minuit2>: Minuit2Minimizer::Contour Invalid function "
                         "minimum\n")  # fmt: skip
        return None
    found = MnContours(minuit._fcn, minuit._fmin._src, minuit.strategy)(ix, iy, npoints)
    if len(found[2]) != npoints:
        sys.stderr.write("Error in <Minuit2>: Minuit2Minimizer::Contour Invalid result from "
                         "MnContours\n")  # fmt: skip
        return None
    return list(found[2])
