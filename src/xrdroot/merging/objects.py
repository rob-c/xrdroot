"""The objects ``hadd`` adds up, added up as ROOT's own ``Merge`` methods do.

A histogram or profile is ``TH1::Merge``: the bins, the squares of the
weights, the running sums and the entries all add, which needs the same bins
in each - two histograms binned differently are refused by name, since
adding them bin by bin would put one histogram's counts in the other's bins.
An efficiency is ``TEfficiency::Merge``: what passed added to what passed,
and what was tried to what was tried. A graph is ``TGraph::Merge``: the
points of each after the points of the one before, with their error bars -
bars of the kind the first graph keeps, zero for a graph that kept none -
and a multigraph is ``TMultiGraph::Merge``, each one's graphs after the last's. A
``TParameter`` says itself how it is merged (see :mod:`xrdroot.parameters`).

Anything else is not added up here, and :mod:`.files` says what becomes of
it: what ROOT does with an object it has no ``Merge`` for, which is to carry
each file's copy over as it is.
"""

from __future__ import annotations

import copy as _copy
from typing import Any

import numpy as np

from ..buffer import Listed
from ..efficiency import Efficiency
from ..graph import Graph, _core
from ..hist import Histogram
from ..kinds import dress
from ..ndhist import NDHistogram
from ..parameters import merge_parameters, number_of
from ..stacks import MultiGraph, Stack
from ..winfo import INFOS
from ..writer import Record

__all__ = ["MERGERS", "list_record", "mergeable", "read_for_merging"]


def merge_histograms(first: Histogram, other: Histogram) -> Histogram:
    """``TH1::Merge`` of two, which ``Profile`` does as ``TProfile::Merge``."""
    return type(first).merge([first, other])


def merge_efficiencies(first: Efficiency, other: Efficiency) -> Efficiency:
    """``TEfficiency::Merge``: the two histograms of each added to the other's."""
    members = dict(first.members)
    members["fPassedHistogram"] = Histogram.merge([first.passed, other.passed])
    members["fTotalHistogram"] = Histogram.merge([first.total, other.total])
    return Efficiency(first.classname, members)


def _bars(pair: Any, count: int) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """A graph's bars along one axis, low and high, or zero where it kept none."""
    if pair is None:
        return np.zeros(count), np.zeros(count)
    return pair[0], pair[1]


def _even(low: np.ndarray[Any, Any], high: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """One bar for both sides, as ``TGraphErrors::GetErrorX`` makes of two."""
    return np.asarray(np.sqrt((low * low + high * high) / 2))


def _joined_bars(members: dict[str, Any], classname: str, graphs: tuple[Graph, ...]) -> None:
    """The error bars of every graph, one after another, kept as ``classname`` keeps them."""
    across = [_bars(graph.xerr, len(graph)) for graph in graphs]
    upward = [_bars(graph.yerr, len(graph)) for graph in graphs]
    if classname == "TGraphErrors":
        members["fEX"] = np.concatenate([_even(*pair) for pair in across])
        members["fEY"] = np.concatenate([_even(*pair) for pair in upward])
    elif classname == "TGraphAsymmErrors":
        _uneven_bars(members, "fEXlow", "fEXhigh", across)
        _uneven_bars(members, "fEYlow", "fEYhigh", upward)


def _uneven_bars(members: dict[str, Any], low: str, high: str, pairs: list[Any]) -> None:
    """The bars below and above, each side of every graph one after another."""
    members[low] = np.concatenate([pair[0] for pair in pairs])
    members[high] = np.concatenate([pair[1] for pair in pairs])


def merge_graphs(first: Graph, other: Graph) -> Graph:
    """``TGraph::Merge``: the other's points after this one's, bars and all.

    The class is the first graph's, and so is everything else about it -
    its title, its drawing attributes, the functions fitted to it - except
    the histogram ROOT keeps to draw its axes, which the new points would
    not fit and ROOT makes again.
    """
    members = _copy.deepcopy(first.members)
    core = _core(members)
    assert core is not None  # a Graph cannot be made without one
    graphs = (first, other)
    core["fNpoints"] = len(first) + len(other)
    core["fX"] = np.concatenate([graph.x for graph in graphs])
    core["fY"] = np.concatenate([graph.y for graph in graphs])
    core["fHistogram"] = None
    _joined_bars(members, first.classname, graphs)
    return Graph(first.classname, members)


def merge_multigraphs(first: MultiGraph, other: MultiGraph) -> MultiGraph:
    """``TMultiGraph::Merge``: the other's graphs after this one's, each as it was."""
    members = dict(first.members)
    members["fGraphs"] = [*first, *other]
    return MultiGraph(first.classname, members)


def merge_stacks(first: Stack, other: Stack) -> Stack:
    """Add matching histogram names, keeping the order and draw options of the first copy."""
    kept = list(first)
    options = _options(first)
    indices = {hist.name: index for index, hist in enumerate(kept)}
    for hist, option in zip(other, _options(other), strict=True):
        if hist.name in indices:
            at = indices[hist.name]
            kept[at] = merge_histograms(kept[at], hist)
        else:
            indices[hist.name] = len(kept)
            kept.append(hist)
            options.append(option)
    members = dict(first.members, fHists=Listed(kept, options), fHistogram=None)
    return Stack(first.classname, members)


def _options(stack: Stack) -> list[str]:
    given = getattr(stack.members.get("fHists"), "options", ())
    return [*given, *([""] * (len(stack) - len(given)))]


def merge_nd(first: NDHistogram, other: NDHistogram) -> NDHistogram:
    """Combine dense and sparse bins by coordinates, including underflow and overflow."""
    if [a["fNbins"] for a in first.rows] != [a["fNbins"] for a in other.rows]:
        raise ValueError("The multidimensional histograms have different bin counts.")
    result = _copy.deepcopy(first)
    add_nd(result, other, 1.0)
    return result


def add_nd(engine: Any, theirs: Any, c: float) -> None:
    """Use the same bin and error accumulation for THnBase.Add and file merging."""
    if not engine.errors and theirs.errors:
        engine.enable_errors()
    errors = engine.errors
    sparse = hasattr(engine, "chunks")
    coordinates, values, _ = theirs.filled()
    for bin, (where, value) in enumerate(zip(coordinates.tolist(), values.tolist(), strict=True)):
        err2 = theirs.error2(bin) * c * c if errors else 0.0
        if sparse and value == 0 and err2 == 0:
            continue
        mine = engine.bin(where, allocate=True)
        if errors:
            engine.add_error2(mine, err2)
        engine.add_content(mine, c * value)
    _add_sums(engine, theirs, c, errors)


def _add_sums(engine: NDHistogram, theirs: NDHistogram, c: float, errors: bool) -> None:
    engine.tsumw += c * theirs.tsumw
    if errors:
        engine.tsumw2 += c * c * theirs.tsumw2
        for d in range(engine.dimensions):
            engine.tsumwx[d] += c * theirs.tsumwx[d]
            engine.tsumwx2[d] += c * theirs.tsumwx2[d]
    engine.entries += c * theirs.entries


class _ListRecord(Record):
    """A sequential collection keeps its own name independently of its file key."""


def list_record(key: Any, source: Any, items: Listed) -> Record:
    """Turn raw list entries into the same objects a merge sees at the top level."""
    buf = key.buffer(source)
    buf.header()
    buf.tobject()
    name = buf.string()
    return _ListRecord(key.classname, _entries(items, {}), key.title, name)


def _entries(items: Listed, memo: dict[int, Any]) -> Listed:
    """A reference to an earlier member has no class tag of its own."""
    held = Listed(options=items.options)
    for item, name in zip(items, items.classes, strict=True):
        if id(item) not in memo:
            memo[id(item)] = _as_object(item, name, memo)
        held.append(memo[id(item)])
    return held


def _as_object(item: Any, name: str, memo: dict[int, Any]) -> Any:
    if isinstance(item, Listed):
        return _ListRecord(name, _entries(item, memo))
    made = dress(name, item)
    return Record(name, item) if isinstance(made, dict) else made


def _merge_lists(first: _ListRecord, other: _ListRecord) -> _ListRecord:
    """TSeqCollection pairs positions and appends copies of entries without Merge."""
    items, incoming = first.members, other.members
    for i, (left, right) in enumerate(zip(list(items), incoming, strict=False)):
        combine = mergeable(left)
        if combine is None:
            items.append(right)
            items.options.append(incoming.options[i])
        elif left.classname != right.classname:
            raise ValueError(f"list member {i} is a {left.classname} and a {right.classname}")
        else:
            items[i] = combine(left, right)
    return first


#: How each kind of object is merged with the next, by the class it comes back as.
MERGERS: dict[type, Any] = {
    _ListRecord: _merge_lists,
    Histogram: merge_histograms,
    Efficiency: merge_efficiencies,
    Graph: merge_graphs,
    MultiGraph: merge_multigraphs,
    Record: merge_parameters,
    Stack: merge_stacks,
    NDHistogram: merge_nd,
}

#: The graphs this kit does not merge even though it can write them again: a
#: ``TGraphMultiErrors`` carries a layer of y errors per kind of uncertainty and the mode
#: they add up by, and ``merge_graphs`` joins points and one pair of bars - so merging two
#: of them would keep half of what they are. They are carried over as they were written.
LAYERED = "TGraphMultiErrors"


def read_for_merging(value: Any, classname: str) -> Any:
    """What was read of a ``classname``, saying its own class: a ``TParameter`` is read as its
    members alone."""
    return Record(classname, value) if number_of(classname) is not None else value


def mergeable(value: Any) -> Any:
    """How ``value`` is merged with another like it, or ``None`` if it is not merged here.

    It has to be one of the kinds above, and of a class this library can write again;
    a layered graph is written but not merged, for the reason :data:`LAYERED` gives.
    """
    classname = getattr(value, "classname", None)
    if classname not in INFOS or classname == LAYERED:
        return None
    if type(value) is Record and number_of(str(classname)) is None:
        return None
    for kind, merger in MERGERS.items():
        if isinstance(value, kind):
            return merger
    return None
