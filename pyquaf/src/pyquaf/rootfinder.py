"""Finding a root by scanning a grid, then minimising ``|f|`` inside the step that changed sign.

``MinimStep`` walks ``npx`` points up from the lower end and stops at the first
step the function changes sign over - or lands on zero; Brent's minimiser
(:func:`~.minimize1d.minim_brent`) then takes ``|f|`` to its floor inside that
step. The pair is repeated, narrowing, up to eleven times, until the minimiser
converges. This is not :func:`~.roots.brent_root`, which needs a bracket with a
sign change to start from: a caller that has only a range of interest wants
this one.

What the scan cannot do it says through :class:`NotFound` rather than on the
error stream, because where a diagnostic goes is the caller's business: a
program prints it, a test captures it, and a library returns it.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import NamedTuple

from .minimize1d import minim_brent

__all__ = ["FoundRoot", "NotFound", "root_by_scan"]

#: Tries at narrowing the range before the root is given up on.
PASSES = 11


class NotFound(NamedTuple):
    """Why no root was found.

    ``where`` is ``"grid"`` when the scan found no sign change in any of its
    steps, ``"interval"`` when a pass was handed an empty range, and
    ``"diverged"`` when the minimiser would not converge in the range left.
    ``low``, ``high`` and ``npx`` are the scan's own range and count, which are
    what a diagnostic about ``"grid"`` has to quote.
    """

    where: str
    low: float
    high: float
    npx: int


class FoundRoot(NamedTuple):
    """Whether a root was found, the root, and - when it was not - why."""

    ok: bool
    root: float
    missing: NotFound | None = None


def _bracket(fn: Callable[[float], float], xmin: float, xmax: float,
             npx: int) -> tuple[float, float, float, bool]:  # fmt: skip
    """The middle of the first step the sign changes over, and its ends, and whether found."""
    dx = (xmax - xmin) / (npx - 1)
    last, value = xmin, fn(xmin)
    if value == 0:
        return xmin, xmin, xmin, True
    for i in range(1, npx):
        x = xmin + i * dx
        y = fn(x)
        if y == 0:
            return x, x, x, True
        if math.copysign(1.0, y) * math.copysign(1.0, value) < 0:
            return 0.5 * (last + x), last, x, True
        last, value = x, y
    return 0.0, 1.0, 0.0, False


def root_by_scan(fn: Callable[[float], float], low: float, high: float, npx: int = 100,
                 max_iter: int = 100, abs_tol: float = 1e-8,
                 rel_tol: float = 1e-10) -> FoundRoot:  # fmt: skip
    """The first root of ``fn`` in ``[low, high]`` found this way, or why none was.

        >>> root_by_scan(lambda x: x * x - 2.0, 0.0, 2.0).root   # doctest: +SKIP
    """
    xmin, xmax, x = low, high, 0.0
    for _ in range(PASSES):
        x, xmin, xmax, found = _bracket(fn, xmin, xmax, npx)
        if not found:
            return FoundRoot(False, 0.0, NotFound("grid", low, high, npx))
        x, ok, xmin, xmax = minim_brent(lambda t: abs(fn(t)), xmin, xmax, x, abs_tol, rel_tol,
                                        max_iter)  # fmt: skip
        if ok:
            return FoundRoot(True, x)
        if xmin > xmax:
            return FoundRoot(False, 0.0, NotFound("interval", low, high, npx))
    return FoundRoot(False, x, NotFound("diverged", low, high, npx))
