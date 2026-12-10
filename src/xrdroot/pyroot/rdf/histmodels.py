"""``TH1DModel`` and its kin made from a histogram: its name, its title and its bins.

ROOT's ``Histo1D(::TH1D("h", "title;x;y", 10, 0, 1), "x")`` converts the histogram to a
``TH1DModel``, which keeps what a constructor of one would be given - the name, the title
without the axes' own, each axis's bins, and of a profile the range it averages and its
error option - and books a new histogram from those. So nothing else of the histogram
reaches the result: not its axes' titles, its contents or squared weights, a range set on
an axis, or the colour of its line. xrdroot's frame books from a histogram too and keeps
more of it, so the model ROOT would keep is made here, as the constructor's arguments.
"""

from __future__ import annotations

from typing import Any

from ...hist import Histogram
from ...profile import Profile

__all__ = ["MODELLED", "of_histogram"]

#: The frame's methods whose first argument is a model.
MODELLED = frozenset({"Histo1D", "Histo2D", "Histo3D", "Profile1D", "Profile2D"})


def of_histogram(hist: Histogram) -> tuple[Any, ...]:
    """The arguments ROOT's model of ``hist`` makes its histogram with: ``TH1DModel(h)`` and
    then ``GetHistogram()``, a ``TProfile1DModel``'s range and option after its bins."""
    parts: list[Any] = [hist.name, hist.title]
    for axis in hist.axes:
        parts.append(axis.nbins)
        parts.extend([axis.low, axis.high] if axis.even else [axis.edges().tolist()])
    if isinstance(hist, Profile):
        parts.extend([*hist.value_range(), str(hist.error_mode)])
    return tuple(parts)
