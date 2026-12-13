"""``TF2`` and ``TF3`` over a box: its integral, and a point of it drawn as the function goes.

Both start from ROOT's own sums. ``Integral`` is ``AdaptiveIntegratorMultiDim``'s cubature at
the tolerance asked for, not the exact answer; ``GetRandom2`` draws from a table of that
integral over each cell of a grid, and ``GetRandom3`` from one of the function in the middle of
each. A fit to points drawn so is ROOT's only if the table is, to the last bit - so each
product is fused into the sum after it wherever ROOT's compiler fuses it.
"""

from __future__ import annotations

from itertools import accumulate, product
from typing import Any, NamedTuple

import numpy as np

from ...cppstd.contraction import fmuladd
from .messages import message

__all__ = ["Cells", "box_integral", "cells", "drawn"]

#: How near ``Integral`` comes, relative to the answer, unless it is told.
TOLERANCE = 1e-6


def box_integral(function: Any, limits: Any, tolerance: float = TOLERANCE) -> float:
    """``Integral(ax, bx, ay, by[, az, bz][, epsrel])`` of a ``TF2`` or a ``TF3``."""
    from .integrators import IntegratorMultiDimOptions as Options

    lows, highs = list(limits[::2]), list(limits[1::2])
    eps = float(tolerance) if tolerance > 0 else Options.DefaultRelTolerance()
    least = float(tolerance) if tolerance > 0 else Options.DefaultAbsTolerance()
    points = max(_calls(function), Options.DefaultNCalls())
    found = _found(function, lows, highs, (least, eps, points))
    if found.status > 0:
        message("Warning", f"{function.ClassName()}::Integral",
                f"failed for {function.GetName()} code={found.status}, maxpts={points}, "
                f"epsrel={tolerance:g}, nfnevl={found.neval}, "
                f"relerr={found.relerr:g} ")  # fmt: skip
    return float(found.value)


def _calls(function: Any) -> int:
    """How often a function may be called for its integral, by how finely it is drawn."""
    count: int = np.prod(function._counts())
    return int(count) * (20 if function.GetNdim() == 2 else 1)


class _Answer(NamedTuple):
    value: float
    relerr: float
    status: int
    neval: int


def _found(function: Any, lows: Any, highs: Any, limits: tuple[float, float, int]) -> Any:
    """The integral by the rule ``IntegratorMultiDimOptions`` says, which is the adaptive one
    unless a program chose another."""
    from ...roofit.cubature import adaptive_integral
    from .integrators import IntegrationMultiDim, IntegratorMultiDim, IntegratorMultiDimOptions

    kind = IntegratorMultiDimOptions.DefaultIntegratorType()
    if kind == IntegrationMultiDim.kADAPTIVE:
        value = function._xrd
        return adaptive_integral(lambda at: value(*at.T), lows, highs, limits[0], limits[1],
                                 limits[2], vectorized=True)  # fmt: skip
    other = IntegratorMultiDim(lambda at: function._xrd(*at), kind, *limits)
    total = other.Integral(lows, highs)
    error = other.Error() / abs(total) if total else other.Error()
    return _Answer(total, error, other.Status(), 0)


class Cells(NamedTuple):
    """The grid a point is drawn from: ``fIntegral``, and each axis's start, step and cells."""

    integral: np.ndarray[Any, Any]
    starts: list[float]
    steps: list[float]
    counts: list[int]


def cells(function: Any) -> Cells | None:
    """The table ``GetRandom2`` or ``GetRandom3`` draws from, x fastest; nothing of a function
    that is zero all over, as ROOT says."""
    dim, span, counts = function.GetNdim(), function.GetRange(), function._counts()
    starts = list(span[:dim])
    steps = [(high - low) / n for low, high, n in zip(starts, span[dim:], counts, strict=True)]
    grid = [at[::-1] for at in product(*(range(n) for n in reversed(counts)))]
    found = (_integrals if dim == 2 else _middles)(function, grid, starts, steps)
    name = f"{function.ClassName()}::GetRandom{dim}"
    if negative := sum(1 for one in found if one < 0):
        message("Warning", name, "function:%s has %d negative values: abs assumed",
                function.GetName(), negative)  # fmt: skip
    integral = np.array(list(accumulate(map(abs, found), initial=0.0)))
    if integral[-1] == 0:
        message("Error", name, "Integral of function is zero")
        return None
    return Cells(integral / integral[-1], starts, steps, counts)


def _integrals(function: Any, grid: Any, starts: Any, steps: Any) -> list[float]:
    found = []
    for i, j in grid:
        x, y = fmuladd(float(i), steps[0], starts[0]), fmuladd(float(j), steps[1], starts[1])
        found.append(box_integral(function, (x, x + steps[0], y, y + steps[1])))
    return found


def _middles(function: Any, grid: Any, starts: Any, steps: Any) -> list[float]:
    places = np.array(grid, dtype=np.float64) + 0.5
    at = [fmuladd(places[:, d], steps[d], starts[d]) for d in range(3)]
    return [float(one) for one in np.broadcast_to(function._xrd(*at), len(grid))]


def drawn(table: Cells, generator: Any) -> list[float]:
    """A point of the cell a number picks. In two dimensions how far along x it is comes from
    what is left of that number, and in three from another."""
    r = float(generator.rndm())
    integral = table.integral
    cell = int(np.searchsorted(integral[:-1], r, side="left"))
    if cell == len(integral) - 1 or integral[cell] != r:
        cell -= 1
    point, along = [], cell
    for start, step, count in zip(table.starts, table.steps, table.counts, strict=True):
        along, at = divmod(along, count)
        point.append(fmuladd(step, float(at), start))
    if len(point) == 3:
        return [fmuladd(step, float(generator.rndm()), corner)
                for step, corner in zip(table.steps, point, strict=True)]  # fmt: skip
    below, above = float(integral[cell]), float(integral[cell + 1])
    share = table.steps[0] * (r - below) / (above - below)
    return [point[0] + share, point[1] + table.steps[1] * float(generator.rndm())]
