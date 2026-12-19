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

__all__ = ["MODELLED", "of_histogram", "weighted_by_type"]

#: The frame's methods whose first argument is a model, and how many columns each fills
#: its axes from - a weight is one more.
MODELLED = {"Histo1D": 1, "Histo2D": 2, "Histo3D": 3, "Profile1D": 2, "Profile2D": 3}


def weighted_by_type(name: str, given: list[Any], types: tuple[str, ...]) -> list[Any]:
    """``Histo2D<int, int, double>(model)``: a type more than the axes is the weight's, and
    with no column named ROOT takes them all - the weight too - from the default columns.
    The frame does when each place is given an empty name; ``Histo1D<double, int>()``,
    which has no model either, is the same of a histogram that finds its own bins."""
    count = MODELLED.get(name)
    if count is None or len(types) != count + 1 or len(given) > 1:
        return given
    return [*given, *[""] * len(types)]


#: The bins and the range of each axis of the model ROOT books for C++'s empty braces,
#: ``Histo2D({}, "x", "y")``: 128 bins from 0 to 64, as ROOT 6.40.04's own does.
EMPTY = (128, 0.0, 64.0)

#: The methods whose ``{}`` is that model - a histogram of many axes, ROOT's ``Histo1D()``
#: of no model finding its own bins instead.
BRACED = {"Histo1D": 1, "Histo2D": 2, "Histo3D": 3}


def of_braces(name: str) -> tuple[Any, ...] | None:
    """``Histo2D({}, "x", "y")``: C++'s empty braces are ROOT's default model, which is a
    histogram of ``EMPTY``'s bins and range on each axis; ``None`` for a method that has
    no such model."""
    count = BRACED.get(name)
    return None if count is None else ("", "") + EMPTY * count


def is_braces(value: Any) -> bool:
    """Is this argument the empty braces of C++, ``{}``?"""
    return isinstance(value, (list, tuple, dict)) and not value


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
