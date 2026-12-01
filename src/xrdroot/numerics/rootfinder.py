"""``BrentRootFinder::Solve``, ROOT's way: a grid to bracket a root, then Brent on ``|f|``.

``BrentMethods::MinimStep`` walks ``npx`` points from the lower end and stops at
the first step the function changes sign over - or lands on zero; ``MinimBrent``
then minimises ``|f|`` inside that step, and ``Solve`` repeats the pair, narrowing,
up to eleven times. This is not GSL's Brent solver (:mod:`.roots`), which needs
a bracket to start from; a caller with only a range of interest wants this one.

The scan is :func:`pyquaf.root_by_scan`, which answers *why* it found nothing
instead of printing. ROOT's own reasons are on the error stream, in ROOT's
words and to ROOT's precision, so a macro's output is ROOT's output - which is
why the printing is here and not in the engine.
"""

from __future__ import annotations

import sys
from collections.abc import Callable

from pyquaf.rootfinder import (  # noqa: F401 - every name the engine module has
    PASSES,
    FoundRoot,
    NotFound,
    _bracket,
    root_by_scan,
)

__all__ = ["brent_root_finder"]


def _said(missing: NotFound) -> None:
    """The lines ROOT writes when the root finder comes back with nothing."""
    empty = "Error in <ROOT::Math::BrentRootFinder>: Interval does not contain a root\n"
    if missing.where == "grid":
        # ROOT's ``_bracket`` prints this itself and then hands back an empty range,
        # which ``Solve`` reports as an interval with no root in it: both lines, then.
        where = "Info in <ROOT::Math::BrentMethods::MinimStep>: "
        found = f"xmin = {missing.low:.6g} xmax = {missing.high:.6g} npts = {missing.npx}\n"
        sys.stderr.write(f"{where}Grid search failed to find a root in the  interval \n")
        sys.stderr.write(f"{where}{found}")
        sys.stderr.write(empty)
    elif missing.where == "diverged":
        sys.stderr.write("Error in <ROOT::Math::BrentRootFinder::Solve>: Search didn't converge\n")
    else:
        sys.stderr.write(empty)


def brent_root_finder(fn: Callable[[float], float], low: float, high: float, npx: int = 100,
                      max_iter: int = 100, abs_tol: float = 1e-8,
                      rel_tol: float = 1e-10) -> tuple[bool, float]:  # fmt: skip
    """``BrentRootFinder::Solve``: whether a root was found, and the root."""
    found = root_by_scan(fn, low, high, npx, max_iter, abs_tol, rel_tol)
    if found.missing is not None:
        _said(found.missing)
    return found.ok, found.root
