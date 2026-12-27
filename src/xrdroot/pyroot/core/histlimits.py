"""``THLimitsFinder``: ROOT's axis limits and binning helper, as a static surface.

The arithmetic lives in :func:`xrdroot.limits.optimize_limits`, a statement-for-
statement port of ``THLimitsFinder`` shared with the drawing code.  This class
puts ROOT's name and by-reference signature over it for macros that ask for an
axis directly, as ``THLimitsFinder::OptimizeLimits`` does when a histogram has
no range yet.
"""

from __future__ import annotations

from typing import Any

from ...limits import optimize_limits
from .refs import load, store

__all__ = ["THLimitsFinder"]


class THLimitsFinder:
    """``THLimitsFinder``: the nice axis ends and bin counts ROOT chooses."""

    @staticmethod
    def OptimizeLimits(
        nbins: Any, newbins: Any, xmin: Any, xmax: Any, isInteger: Any
    ) -> None:
        """``OptimizeLimits``: round ``xmin``..``xmax`` into ``nbins`` bins, writing back.

        ``newbins``, ``xmin`` and ``xmax`` are by-reference in ROOT's signature,
        so each is filled through :func:`store`, whether it is a ``Cell`` from a
        translated macro or a Python object with a ``value`` attribute.
        """
        found = optimize_limits(int(nbins), load(xmin), load(xmax), bool(isInteger))
        store(newbins, found.nbins)
        store(xmin, found.low)
        store(xmax, found.high)
