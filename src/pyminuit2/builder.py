"""Minuit2's variable-metric builder, as pure functions.

``MnMigrad`` in :mod:`pyminuit2` is a descent of its own: it seeds its metric from a
finite-difference Hessian, searches along a parabolic line, and updates with BFGS. That gets the
right answer, but not *Minuit2's* answer, and the tests that pin a ROOT fit to ``rtol=1e-9`` or a
call count to 74 measure the difference. This module is where the pieces of Minuit2's own builder
live - the seed metric, the line search's parabola, the Davidon update - so that ``MnMigrad`` can
be driven by them instead, one named piece at a time, each checked on its own.

Nothing here touches a parameter object: every function takes numbers and answers numbers, which
is what makes them checkable against Minuit2's formulae without a fit in the way.
"""

from __future__ import annotations

from typing import Any


def seed_metric(errors: list[float], up: float = 1.0) -> list[list[float]]:
    """``MnSeedGenerator``'s starting metric: ``2 * up * step**2`` on the diagonal, nothing off it.

    Minuit2 starts in the coordinates the caller gave steps in, so the first direction is
    ``-G g`` with ``G`` that diagonal. A step of zero cannot scale anything, so it falls back to
    one - Minuit refuses such a parameter outright, and this is the arithmetic half of that.
    """
    size = len(errors)
    made = [[0.0] * size for _ in range(size)]
    for index, error in enumerate(errors):
        step = abs(float(error)) or 1.0
        made[index][index] = 2.0 * float(up) * step * step
    return made


def parabola(value: float, slope: float, step: float, ahead: float) -> float | None:
    """The step to the foot of the parabola through ``(0, value)`` and ``(step, ahead)``.

    Minuit's ``MnLineSearch::Parabola``: with the slope at the start known and one point ahead,
    the quadratic's foot is ``-slope * step**2 / (2 * (ahead - value - slope * step))``. It
    returns ``None`` where the curvature is not positive - a line that does not turn upward has
    no foot, and Minuit then keeps the point it already has.
    """
    curvature = 2.0 * (ahead - value - slope * step)
    if curvature <= 0.0:
        return None
    return -slope * step * step / curvature


def davidon(metric: list[list[float]], moved: list[float],
            change: list[float]) -> list[list[float]]:  # fmt: skip
    """``DavidonErrorUpdater``'s correction: ``G + s s'/(s y) - (G y)(G y)'/(y G y)``.

    ``moved`` is the step taken and ``change`` the gradient's change over it, so ``s y`` is the
    surface's curvature along that step. A pair that is not positively curved teaches nothing
    (Minuit reports ``delgam < 0`` and skips the update), and neither does a degenerate one, so
    the metric comes back unchanged rather than with a division by zero in it.
    """
    size = len(moved)
    curvature = sum(moved[index] * change[index] for index in range(size))
    if curvature <= 0.0:
        return metric
    scaled = [sum(metric[row][column] * change[column] for column in range(size))
              for row in range(size)]
    spread = sum(change[index] * scaled[index] for index in range(size))
    if spread <= 0.0:
        return metric
    return [[metric[row][column] + moved[row] * moved[column] / curvature
             - scaled[row] * scaled[column] / spread
             for column in range(size)] for row in range(size)]


def nearest_positive_definite(metric: list[list[float]], floor: float = 1e-12) -> Any:
    """The metric made positive definite, which Minuit2's ``MnPosDef`` also does after an update.

    A Davidon update on a nearly flat surface can leave a direction with negative curvature, and
    the builder then refuses to step uphill along it. A symmetric matrix whose every diagonal
    entry exceeds its row's off-diagonal weight is positive definite, so that is the repair: it
    leaves a healthy metric alone and lifts only what the surface has taken below zero.
    """
    size = len(metric)
    work = [[0.5 * (metric[row][column] + metric[column][row]) for column in range(size)]
            for row in range(size)]
    for row in range(size):
        weight = sum(abs(work[row][column]) for column in range(size) if column != row)
        work[row][row] = max(work[row][row], weight + floor)
    return work
