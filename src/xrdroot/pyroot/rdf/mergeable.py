"""``ROOT::Detail::RDF::GetMergeableValue`` and ``MergeValues``: results added up by hand.

ROOT's distributed ``RDataFrame`` sends each task's results back as *mergeable values* and
adds them up; a program may ask a booked result for one itself, and add two frames'
results together. ROOT keeps a number beside each value to add it by - a mean's count, a
standard deviation's count and mean - and xrdroot keeps the accumulator the value is
finished from (:class:`xrdroot.rdf.distributed.Partial`), which adds up to the same
numbers: the sum of what each loop summed, finished once.

What ROOT refuses is refused in its words: results of different actions, cut flows of
different cuts, a variation that is not there.
"""

from __future__ import annotations

import copy
from typing import Any

from ...rdf.distributed import mergeable
from .._distrdf.PythonMergeables import MergeableValue
from .frame import presented
from .vary import RResultMap

__all__ = ["GetMergeableValue", "MergeValues", "RMergeableValue", "RMergeableVariations"]

#: ROOT's ``std::invalid_argument`` for values that were not made by the same action.
DIFFERENT = "Results from different actions cannot be merged together."
#: ROOT's ``std::runtime_error`` for two cut flows that do not name the same cuts.
OTHER_CUTS = "Cutflow report with different cut names cannot be merged."
#: ROOT's ``std::runtime_error`` for a variation a mergeable does not hold.
NO_VARIATION = 'RMergeableVariations: no result with key "{}".'


class RMergeableValue(MergeableValue):
    """``RMergeableValue<T>``: what a booked result is added to others' as."""

    def __init__(self, result: Any) -> None:
        super().__init__(mergeable(result._inner), presented)

    def __bool__(self) -> bool:
        """Does it still hold a value? One given to ``MergeValues`` does not: C++ moves
        the ``unique_ptr`` it was in, which is then null."""
        return self.partial is not None

    def _moved(self) -> RMergeableValue:
        """The value in a pointer of its own, this one left holding nothing."""
        made = copy.copy(self)
        self.partial = None
        return made

    def _made_by(self) -> tuple[type, str]:
        """What says two values may be added: the action, and which of its kinds - a
        ``Min`` is not a ``Max``, though one class finds both."""
        action = self.partial.action
        return type(action), str(action.kind)

    def _cuts(self) -> list[str] | None:
        """The names of a cut flow's cuts, or ``None`` of any other value."""
        value = self.partial.value
        return None if value is None else [str(cut.name) for cut in value]

    def Merge(self, other: Any) -> None:
        if not isinstance(other, RMergeableValue) or other._made_by() != self._made_by():
            raise ValueError(DIFFERENT)
        if other._cuts() != self._cuts():
            raise RuntimeError(OTHER_CUTS)
        super().Merge(other)


class RMergeableVariations:
    """``RMergeableVariations<T>``: a varied result's mergeable values, by key."""

    def __init__(self, results: RResultMap) -> None:
        self._values = {key: RMergeableValue(each) for key, each in results._pointers.items()}

    def __repr__(self) -> str:
        return f"<RMergeableVariations of {', '.join(self._values)}>"

    def GetKeys(self) -> Any:
        from ..stl import std

        return std.vector["std::string"](list(self._values))

    def GetVariation(self, key: Any) -> Any:
        """The value under ``key``, everything merged into it added up."""
        if str(key) not in self._values:
            raise RuntimeError(NO_VARIATION.format(key))
        return self._values[str(key)].GetValue()

    def Merge(self, other: Any) -> None:
        if not isinstance(other, RMergeableVariations) or list(other._values) != list(self._values):
            raise ValueError(DIFFERENT)
        for key, mine in self._values.items():
            mine.Merge(other._values[key])


def GetMergeableValue(result: Any) -> Any:
    """``GetMergeableValue(result)``: the mergeable value of a booked result, or of the
    results ``VariationsFor`` gave - the loop run for it first, if it has not been."""
    if isinstance(result, RResultMap):
        return RMergeableVariations(result)
    return RMergeableValue(result)


def MergeValues(first: Any, *others: Any) -> Any:
    """``MergeValues(a, b, ...)``: every other value added into the first, which is given
    back in a pointer of its own - the ones passed in are left null, as the ``unique_ptr``
    a C++ program moves in are. Varied values are added in place, by reference, as ROOT's
    overload for them takes them."""
    for other in others:
        first.Merge(other)
    if isinstance(first, RMergeableVariations):
        return first
    for other in others:
        other._moved()
    return first._moved()
