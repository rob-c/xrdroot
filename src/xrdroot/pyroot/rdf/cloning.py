"""``ROOT::Internal::RDF``'s functions for running one graph again over other entries.

ROOT's distributed ``RDataFrame`` builds a task's computation graph once in each process
and, for the next task there, points it at another range of entries - or at other files
altogether - and books each result again, rather than building the graph a second time.
A program may do the same by hand: ``ChangeEmptyEntryRange``, ``ChangeBeginAndEndEntries``
and ``ChangeSpec`` say what the frame reads from now on, ``CloneResultAndAction`` books a
result again for it, and ``TriggerRun`` runs the loop.

What has its value keeps it: only what is booked, or booked again, after a change is
computed over the new entries.
"""

from __future__ import annotations

from typing import Any

from ...rdf.distributed import point_at, point_empty_at, rebook, run, source_of
from ...rdf.variations import NOMINAL
from .frame import RResultPtr
from .vary import RResultMap

__all__ = [
    "CloneResultAndAction",
    "ChangeEmptyEntryRange",
    "ChangeBeginAndEndEntries",
    "ChangeSpec",
    "TriggerRun",
]


def _again(pointer: RResultPtr, inner: Any) -> RResultPtr:
    """A pointer at ``inner`` that hands out its value as ``pointer`` does its own."""
    return RResultPtr(inner, pointer._taken, pointer._kinds)


def CloneResultAndAction(result: Any, outputFileName: Any = None) -> Any:
    """``CloneResultAndAction(result)``: the same action booked again on the same graph,
    with a result of its own - every variation's, of a result map, and a ``Snapshot``'s
    into ``outputFileName``, which is what keeps it from writing over the first one's file."""
    if isinstance(result, RResultMap):
        cloned = rebook(result._inner)
        return RResultMap(cloned, _again(result._pointers[NOMINAL], cloned.results[NOMINAL]))
    filename = None if outputFileName is None else str(outputFileName)
    return _again(result, rebook(result._inner, filename))


def ChangeEmptyEntryRange(node: Any, newRange: Any) -> None:
    """``ChangeEmptyEntryRange(df, {begin, end})``: the entries a frame of no data makes."""
    begin, end = newRange
    point_empty_at(node._inner, int(begin), int(end))


def ChangeBeginAndEndEntries(node: Any, begin: Any, end: Any) -> None:
    """``ChangeBeginAndEndEntries(df, begin, end)``: the entries of its data a frame reads -
    up to the last there is, when ``end`` is past it."""
    stop = min(int(end), len(source_of(node._inner)))
    point_at(node._inner, int(begin), stop)


def ChangeSpec(node: Any, spec: Any) -> None:
    """``ChangeSpec(df, spec)``: the frame reads the samples of another ``RDatasetSpec``,
    through its range of entries, the graph built on it staying as it is."""
    whole, begin, stop = spec.shown()
    point_at(node._inner, begin, stop, source_of(whole))


def TriggerRun(node: Any) -> None:
    """``TriggerRun(df)``: the frame's loop, now, over everything booked since the last."""
    run(node._inner)
