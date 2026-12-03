"""A loop over a reader's array of four-vectors, filling histograms from each, in one batch.

``while (reader.Next()) for (auto &&track : tracks) h->Fill(track.Pt(), ...);``
asks every element of every entry the same questions, one vector at a time:
twenty-six microseconds a track, which over the twenty-four million tracks of
``imt_parTreeProcessing`` is ten minutes. The branches under the array hold each
coordinate of every element in a column, so the questions are asked of whole
columns at once (:class:`~xrdroot.pyroot.core.genvector.FourVectorColumns`)
and each histogram is filled with the columns of its arguments - which is the
same entries, in the same order, filled with the same numbers, as the loop
would fill one at a time. A coordinate no question asks for is never read: the
energy, for a loop of momenta, is a quarter of the file left where it is.

The loop runs as written instead, before anything is read, when the objects
are not those: a reader of a list of entries, an array of another class, a
histogram that is not a plain ``TH1`` or ``TH2`` of fixed bins, the same
histogram filled twice (whose fills the loop interleaves), or a question no
column answers.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, cast

import numpy as np

from ...hist import Histogram
from ...pyroot.core.declared import find_class
from ...pyroot.core.genvector import FourVectorColumns
from ...pyroot.core.hists import TH1D, TH1F, TH2D, TH2F
from ...pyroot.trees.layout import element_class
from ...pyroot.trees.reader import TTreeReader, TTreeReaderArray
from ...roofit.fitting import hfnative
from .ntuplefill import _canonical, _entries, _filled_alike, _valid_axis

__all__ = ["fill_reader_array_histograms"]

#: The class of an element a batch is made of: GenVector's Cartesian four-vector, as files
#: spell it, which ``TTreeReaderArray`` hands a loop as a ``PxPyPzEVector``.
FOUR_VECTOR = "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >"

#: The branches under the array's that hold its elements' coordinates, in the vector's order.
COORDINATES = ("fCoordinates.fX", "fCoordinates.fY", "fCoordinates.fZ", "fCoordinates.fT")

#: The histograms a batch fills, by how many coordinates each takes.
FILLED: dict[int, tuple[type, ...]] = {1: (TH1F, TH1D), 2: (TH2F, TH2D)}

#: How many entries are read and filled at a time: memory is a step's columns, not a tree's.
STEP = 2_000

#: Where the methods the loop reads the array's elements by are defined: what they must be.
READ = ("TTreeReaderArray.__iter__", "TTreeReaderArray._items", "TTreeReaderArray._members",
        "_Read._value", "_Read._attach")


def _of_reader(reader: Any, array: Any) -> bool:
    """A reader of a tree's every entry, and an array of its, read as the loop reads it."""
    if type(reader) is not TTreeReader or reader._list is not None or reader.GetTree() is None:
        return False
    if not isinstance(array, TTreeReaderArray) or array._reader is not reader:
        return False
    return all(_canonical(array, name.rsplit(".", 1)[1], ("xrdroot.pyroot.trees.reader", name))
               for name in READ)


def _array_columns(reader: Any, array: Any) -> list[str] | None:
    """The branches holding a reader's array's coordinates, when the loop's elements are
    four-vectors made from them - else ``None``."""
    if not _of_reader(reader, array) or not _of_four_vectors(array):
        return None
    names = [f"{array._leaf.column}.{name}" for name in COORDINATES]
    leaves = [reader.GetTree()._leaf_info(name) for name in names]
    return None if any(leaf is None or leaf.counter is None for leaf in leaves) else names


def _of_four_vectors(array: Any) -> bool:
    """An array whose elements the loop is handed as ``PxPyPzEVector``\\ s: of a file's
    four-vectors, and of no class of the macro's own of that name."""
    array._attach()
    return bool(element_class(array._branch, array._leaf) == FOUR_VECTOR
                and not find_class(FOUR_VECTOR))


def _dimension(histogram: Any, bound: int) -> int | None:
    """How many coordinates a plain histogram of fixed bins is filled with - ``None`` for
    any other, or one whose count of entries a batch of ``bound`` more could round."""
    found = [dim for dim, kinds in FILLED.items() if hfnative.instance(histogram, kinds)]
    if not found or histogram.__dict__.get("_auto_axes"):
        return None
    if not _axes_alike(histogram._xrd, found[0]):
        return None
    return found[0] if _filled_alike(histogram) and _entries(histogram, bound) else None


def _axes_alike(held: Any, dimension: int) -> bool:
    """The histogram a ``TH1`` or ``TH2`` keeps, of that many fixed axes."""
    if not hfnative.instance(held, (Histogram,)) or type(held.axes) is not tuple:
        return False
    return bool(len(held.axes) == dimension and all(_valid_axis(axis) for axis in held.axes))


def _bound(reader: Any, names: list[str]) -> int:
    """At most how many elements the array holds: its first coordinate's bytes, eight each."""
    info = reader.GetTree()._branch_info(names[0])
    return int(info.tot_bytes) // 8 + 1


def _given(value: Any) -> bool:
    """A fill's argument as the batch has it: a column of doubles, or one plain number."""
    if type(value) is np.ndarray:
        return bool(value.ndim == 1 and value.dtype == np.float64)
    return type(value) in (int, float)


class _Noted:
    """Coordinates that hold nothing, each noted as it is read: what a fill's questions read."""

    def __init__(self) -> None:
        self.read: set[int] = set()

    def __getitem__(self, index: int) -> Any:
        self.read.add(index)
        return np.empty(0)


def _asked_alike(asked: Callable[[Any], Any], dimensions: list[int]) -> list[int] | None:
    """The coordinates the questions read - the first, if they read none, for the count of
    elements - when every question is one a column answers and every fill takes what it is
    given; else ``None``. Asked of no element at all, so that a question none answers costs
    nothing, and a coordinate no question reads is never read from the file."""
    noted = _Noted()
    try:
        with np.errstate(all="ignore"):
            given = asked(FourVectorColumns(noted))
    except (AttributeError, ArithmeticError, TypeError):
        return None
    if not all(len(arguments) in (dim, dim + 1) and all(map(_given, arguments))
               for arguments, dim in zip(given, dimensions, strict=True)):
        return None
    return sorted(noted.read) or [0]


def _prepared(reader: Any, array: Any, histograms: Sequence[Any],
              asked: Callable[[Any], Any]) -> dict[int, str] | None:
    """The branch of each coordinate the batch reads, by its place in the vector - or
    ``None`` when the loop must run as written."""
    names = _array_columns(reader, array)
    if names is None or len({id(histogram) for histogram in histograms}) != len(histograms):
        return None
    bound = _bound(reader, names)
    dimensions = [_dimension(histogram, bound) for histogram in histograms]
    read = None if None in dimensions else _asked_alike(asked, cast(list[int], dimensions))
    return None if read is None else {index: names[index] for index in read}


def _filled(histograms: Sequence[Any], given: Sequence[Sequence[Any]], count: int) -> None:
    """Each histogram filled with its arguments' columns - a number given once, every time."""
    for histogram, arguments in zip(histograms, given, strict=True):
        histogram.Fill(*(value if type(value) is np.ndarray else np.full(count, float(value))
                         for value in arguments))


def fill_reader_array_histograms(reader: Any, array: Any, histograms: Sequence[Any],
                                 asked: Callable[[Any], Any]) -> bool:
    """The loop over every entry left to ``reader`` and every element of ``array`` in it,
    filling ``histograms`` with what ``asked`` gives of the element, at once - and the reader
    left past the last entry, as the loop leaves it.

    False, before anything is read or filled, when the loop must run as written.
    """
    with hfnative.checking():
        names = _prepared(reader, array, histograms, asked)
        if names is None:
            return False
    tree = reader.GetTree()._batch._source()
    start, stop = max(reader.GetCurrentEntry() + 1, reader._begin), reader._stop()
    for low in range(start, stop, STEP):
        high = min(low + STEP, stop)
        columns = {index: np.asarray(tree[name].array(low, high).content, dtype=np.float64)
                   for index, name in names.items()}
        count = len(next(iter(columns.values())))
        if count:
            # An infinity or a NaN is no more remarked on in a column than in C's arithmetic.
            with np.errstate(all="ignore"):
                given = asked(FourVectorColumns(columns))
                _filled(histograms, given, count)
    if stop > start:
        reader.SetEntry(stop - 1)
    reader.SetEntry(max(start, stop))
    return True
