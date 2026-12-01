"""Fumili: ROOT's Gauss-Newton fitter for a chi-square, in pure Python.

ROOT's ``TFumili`` minimises a sum of squares by treating the function as a quadratic
near its minimum - one Newton step on a numerically measured Hessian, damped so a
step that does not descend is shortened rather than taken. That is the whole
algorithm here, and it is deliberately not MIGRAD's variable metric: a chi-square
close to its minimum is a quadratic, so the Newton step lands on the answer in
two or three passes where a metric-based descent crawls.

No compiled extension is involved, and nothing in this module knows about ROOT:
it takes a callable of the parameters and returns plain numbers, which is what
``xrdroot.pyroot.core.fumili`` wraps in ROOT's names.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

__all__ = ["FumiliResult", "minimize"]

#: How many Newton passes to take before giving up.
MAX_STEPS = 200
#: The largest damping the step-shortening loop starts a pass with.
MAX_DAMPING = 1e8
#: A gradient below this, on a parameter scale of one, is a minimum.
GRADIENT_EPS = 1e-10


@dataclass
class FumiliResult:
    """What a Fumili fit found: the parameters, their errors, and the function's value."""

    values: np.ndarray[Any, Any]
    errors: np.ndarray[Any, Any]
    covariance: np.ndarray[Any, Any]
    fval: float
    nfev: int
    valid: bool
    edm: float


def _gradient(fcn: Callable[[np.ndarray[Any, Any]], float], values: np.ndarray[Any, Any],
              step: float) -> np.ndarray[Any, Any]:  # fmt: skip
    """Central differences of the function, one parameter at a time."""
    made = np.zeros(len(values))
    for index in range(len(values)):
        forward, backward = values.copy(), values.copy()
        forward[index] += step
        backward[index] -= step
        made[index] = (fcn(forward) - fcn(backward)) / (2 * step)
    return made


def _hessian(fcn: Callable[[np.ndarray[Any, Any]], float], values: np.ndarray[Any, Any],
             step: float) -> np.ndarray[Any, Any]:  # fmt: skip
    """Central differences of the gradient: the quadratic the Newton step is taken on."""
    size = len(values)
    made = np.zeros((size, size))
    centre = fcn(values)
    for row in range(size):
        forward, backward = values.copy(), values.copy()
        forward[row] += step
        backward[row] -= step
        made[row][row] = (fcn(forward) - 2.0 * centre + fcn(backward)) / (step * step)
        for column in range(row + 1, size):
            corners = []
            for first, second in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                moved = values.copy()
                moved[row] += first * step
                moved[column] += second * step
                corners.append(fcn(moved))
            value = (corners[0] - corners[1] - corners[2] + corners[3]) / (4 * step * step)
            made[row][column] = made[column][row] = value
    return made


def _inside(values: np.ndarray[Any, Any], limits: Any) -> np.ndarray[Any, Any]:
    """``values`` with every one of them kept inside its ``(low, high)``."""
    made = values.copy()
    for index, pair in enumerate(limits):
        low, high = pair if pair is not None else (-np.inf, np.inf)
        made[index] = max(low, min(high, made[index]))
    return made


def minimize(
    fcn: Callable[[Any], float],
    start: Any,
    *,
    errors: Any = None,
    limits: Any = None,
    fixed: Any = None,
    up: float = 1.0,
) -> FumiliResult:
    """Fumili's fit: Newton steps on the measured Hessian, damped until the function descends.

    ``up`` is the rise that counts as one standard deviation - one for a chi-square,
    a half for a likelihood - and the covariance it returns is ``2 * up * H^-1``.
    A fixed parameter keeps its value and gets a zero row and column, as ROOT's
    fitters leave it.
    """
    values, limits, fixed, steps = _prepared(start, errors, limits, fixed)
    size = len(values)
    free = [index for index in range(size) if not fixed[index]]
    calls = 0

    def counted(where: np.ndarray[Any, Any]) -> float:
        nonlocal calls
        calls += 1
        return float(fcn(where))

    value = counted(values)
    edm = np.inf
    for _ in range(MAX_STEPS):
        if not free:
            break
        step = float(np.max(steps[free])) * 1e-3 + 1e-8
        gradient = _gradient(counted, values, step)[free]
        if float(np.max(np.abs(gradient))) < GRADIENT_EPS:
            edm = 0.0
            break
        hessian = _hessian(counted, values, step)[np.ix_(free, free)]
        moved, moved_value, edm = _stepped(counted, values, value, gradient, hessian, free, limits)
        if moved is None:
            break
        values, value = moved, moved_value
        if edm < 1e-12:
            break
    covariance = _covariance(counted, values, steps, free, size, up)
    errors_found = np.sqrt(np.abs(np.diag(covariance)))
    valid = bool(len(free) == 0 or edm < 1e-6)
    return FumiliResult(values, errors_found, covariance, value, calls, valid, float(edm))


def _prepared(start: Any, errors: Any, limits: Any, fixed: Any) -> tuple[Any, Any, Any, Any]:
    """The start values, and each parameter's limits, fixed flag and step size."""
    values = np.asarray(start, dtype=np.float64).copy()
    size = len(values)
    given_limits = list(limits or [None] * size)
    flags = [bool(flag) for flag in (fixed or [False] * size)]
    steps = np.asarray(errors, dtype=np.float64) if errors is not None else np.full(size, 0.1)
    return values, given_limits, flags, np.where(steps > 0, steps, 0.1)


def _covariance(
    counted: Any, values: np.ndarray[Any, Any], steps: np.ndarray[Any, Any],
    free: list[int], size: int, up: float,
) -> np.ndarray[Any, Any]:  # fmt: skip
    """``2 * up * H^-1`` for the free parameters; a fixed one keeps a zero row and column."""
    covariance = np.zeros((size, size))
    if not free:
        return covariance
    step = float(np.max(steps[free])) * 1e-3 + 1e-8
    hessian = _hessian(counted, values, step)[np.ix_(free, free)]
    covariance[np.ix_(free, free)] = 2.0 * up * _inverted(hessian)
    return covariance


def _inverted(matrix: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """``matrix`` inverted, or its pseudo-inverse when it is singular."""
    try:
        return np.linalg.inv(matrix)
    except np.linalg.LinAlgError:
        return np.linalg.pinv(matrix)


def _stepped(counted: Any, values: np.ndarray[Any, Any], value: float,
             gradient: np.ndarray[Any, Any], hessian: np.ndarray[Any, Any],
             free: list[int], limits: Any) -> tuple[Any, float, float]:  # fmt: skip
    """One damped Newton step: take it if it descends, shorten it until it does."""
    damping = 0.0
    for _ in range(40):
        matrix = hessian + damping * np.eye(len(free))
        try:
            move = -np.linalg.solve(matrix, gradient)
        except np.linalg.LinAlgError:
            move = -np.linalg.pinv(matrix) @ gradient
        trial = values.copy()
        trial[free] += move
        trial = _inside(trial, limits)
        trial_value = counted(trial)
        if trial_value < value:
            edm = abs(float(gradient @ (trial[free] - values[free])))
            return trial, trial_value, edm
        damping = 1.0 if damping == 0.0 else min(damping * 10.0, MAX_DAMPING)
    return None, value, float(MAX_DAMPING)
