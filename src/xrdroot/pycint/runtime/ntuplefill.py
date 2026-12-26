"""A callback-free ntuple loop can fill whole columns in their original entry order.

Two loops are filled so: a ``TSeq`` loop reading one ntuple column into one
histogram (:func:`fill_ntuple_histogram`), and ``while (reader.Next())
h->Fill(*value);`` - a reader's one numeric value into one histogram
(:func:`fill_reader_histogram`).
"""
from __future__ import annotations

import inspect
import math
import types
from functools import partial
from typing import Any, cast

import numpy as np

from ...hist import Axis, Histogram, Traits
from ...pyroot.core.hists import TH1D, TH1F
from ...pyroot.core.rootns import TSeqI
from ...pyroot.trees.batch import Batch
from ...pyroot.trees.core import _batch_backing
from ...pyroot.trees.ntuple import TNtuple, TNtupleD
from ...pyroot.trees.reader import TTreeReader, TTreeReaderValue
from ...roofit.fitting import hfnative
from ...tree import Branch, TTree

__all__ = ['fill_ntuple_histogram', 'fill_reader_histogram']

#: The leaf types a reader's value reads as one plain number, which a histogram fills as such.
NUMERIC_LEAVES = frozenset(('Float_t', 'Double_t', 'Int_t', 'UInt_t', 'Short_t', 'UShort_t',
                            'Long64_t', 'ULong64_t'))


def _canonical(node: Any, name: str, definition: tuple[str, str]) -> bool:
    method = inspect.getattr_static(node, name, None)
    if type(method) is property:
        method = method.fget
    return (type(method) is types.FunctionType
            and type(method.__module__) is str and type(method.__qualname__) is str
            and (method.__module__, method.__qualname__) == definition)


def _axis(axis: Any) -> bool:
    if (type(axis) is not Axis or '__getattribute__' in Axis.__dict__
            or '__getattr__' in Axis.__dict__):
        return False
    if not all(type(value) is Traits or hfnative._attribute(value)
               for value in Axis.__dict__.values()):
        return False
    return all(_canonical(axis, name, ('pyhist.hist', 'Axis.' + name))
               for name in ('find_bin', 'edges', 'even'))


def _definitions(tree: Any, histogram: Any) -> bool:
    expected = ((tree, 'GetArgs', ('xrdroot.pyroot.trees.ntuple', 'TNtuple.GetArgs')),
                (tree, 'GetEntry', ('xrdroot.pyroot.trees.reading', '_Reading.GetEntry')),
                (histogram, 'Fill', ('xrdroot.pyroot.core.histbins', 'Bins.Fill')),
                (histogram, '_fill_arrays', ('xrdroot.pyroot.core.histbins', 'Bins._fill_arrays')),
                (histogram._xrd, 'fill', ('pyhist.hist', 'Histogram.fill')))
    return all(_canonical(node, name, definition) for node, name, definition in expected)


def _entries(histogram: Any, count: int) -> bool:
    core = histogram._xrd._core
    if type(core) is not dict:
        return False
    entries = core.get('fEntries')
    return (type(entries) is float and math.isfinite(entries) and entries.is_integer()
            and 0 <= entries <= 2**53 - count)


def _histogram(histogram: Any) -> bool:
    if not hfnative.instance(histogram, (TH1F, TH1D)):
        return False
    auto = histogram.__dict__.get('_auto_axes')
    if auto is not None and (type(auto) is not set or auto):
        return False
    held = histogram._xrd
    if not hfnative.instance(held, (Histogram,)):
        return False
    if type(held.axes) is not tuple or len(held.axes) != 1:
        return False
    return _valid_axis(held.axes[0])


def _valid_axis(axis: Any) -> bool:
    if not _axis(axis):
        return False
    return _axis_values(axis) and _axis_range(axis)


def _axis_values(axis: Any) -> bool:
    return (type(axis.nbins) is int and axis.nbins > 0
            and type(axis.low) is float and type(axis.high) is float
            and type(axis._edges) in (list, np.ndarray) and len(axis._edges) == 0)


def _axis_range(axis: Any) -> bool:
    return math.isfinite(axis.low) and math.isfinite(axis.high) and axis.low < axis.high


def _tree(tree: Any) -> bool:
    if not hfnative.instance(tree, (TNtuple, TNtupleD)):
        return False
    if tree._store is not None or tree._entry_list is not None:
        return False
    return _tree_state(tree) and _tree_backing(tree)


def _tree_state(tree: Any) -> bool:
    state = ((tree._addresses, dict), (tree._disabled, set),
             (tree._friends, list), (tree._aliases, dict))
    if not all(type(value) is kind and not value for value, kind in state):
        return False
    if type(tree._code) is not str or tree._code not in ('f', 'd'):
        return False
    return True


def _tree_backing(tree: Any) -> bool:
    if not hfnative.instance(tree._source, (TTree,)):
        return False
    if not hfnative.instance(tree._batch, (Batch,)):
        return False
    callback = tree._batch._source
    if type(callback) is partial:
        return (callback.func is _batch_backing and not callback.keywords
                and len(callback.args) == 1 and callback.args[0]() is tree)
    return (type(callback) is types.MethodType and callback.__self__ is tree
            and callback.__func__ is cast(Any, type(tree))._backing)


def _columns(tree: Any) -> list[str] | None:
    leaves = tree._leaves()
    if not leaves or any(leaf.typename not in ('Float_t', 'Double_t') or leaf.size != 1
                         or leaf.counter is not None for leaf in leaves):
        return None
    names = tree._columns()
    if not all(type(name) is str and hfnative.instance(tree._source[name], (Branch,))
               for name in names):
        return None
    return cast(list[str], names)


def _sequence(sequence: Any) -> range | None:
    if not hfnative.instance(sequence, (TSeqI,)) or type(sequence._range) is not range:
        return None
    return sequence._range


def _range(tree: Any, entries: range) -> bool:
    return entries.step == 1 and entries.start >= 0 and entries.stop <= tree.GetEntriesFast()


def _prepared(tree: Any, histogram: Any, entries: range, column: int) -> list[str] | None:
    if not _tree(tree) or not _histogram(histogram):
        return None
    if not _range(tree, entries):
        return None
    if not _definitions(tree, histogram) or not _entries(histogram, len(entries)):
        return None
    names = _columns(tree)
    if names is None:
        return None
    return _selected(names, column)


def _selected(names: list[str], column: int) -> list[str] | None:
    return names if type(column) is int and 0 <= column < len(names) else None


def fill_ntuple_histogram(tree: Any, histogram: Any, sequence: Any, column: int) -> bool:
    """Return false before a fill when the original scalar loop must run instead."""
    with hfnative.checking():
        entries = _sequence(sequence)
        if entries is None:
            return False
        if not entries:
            return True
        names = _prepared(tree, histogram, entries, column)
        if names is None:
            return False
    for batch in tree._source.iterate(names, entry_start=entries.start, entry_stop=entries.stop):
        histogram.Fill(np.asarray(batch[names[column]], dtype=tree._code))
    tree.GetEntry(entries.stop - 1)
    return True


def _reader_column(reader: Any, value: Any) -> str | None:
    """The column a reader's value reads, when it is one plain number of the reader's tree."""
    if type(reader) is not TTreeReader or reader._list is not None or reader.GetTree() is None:
        return None
    if not isinstance(value, TTreeReaderValue) or value._reader is not reader:
        return None
    value._attach()
    leaf = value._leaf
    if leaf.size != 1 or leaf.counter is not None or leaf.typename not in NUMERIC_LEAVES:
        return None
    return cast(str, leaf.column)


def _filled_alike(histogram: Any) -> bool:
    expected = ((histogram, 'Fill', ('xrdroot.pyroot.core.histbins', 'Bins.Fill')),
                (histogram, '_fill_arrays', ('xrdroot.pyroot.core.histbins', 'Bins._fill_arrays')),
                (histogram._xrd, 'fill', ('pyhist.hist', 'Histogram.fill')))
    return all(_canonical(node, name, definition) for node, name, definition in expected)


def fill_reader_histogram(reader: Any, histogram: Any, value: Any) -> bool:
    """``while (reader.Next()) h->Fill(*value);`` at once: every entry the loop would read
    filled in their order, and the reader left past the last, as the loop leaves it.

    False, before a fill, when the loop must run as written: a reader of a list
    of entries, a value that is not one number of a branch, a histogram that is
    not a plain ``TH1F`` or ``TH1D`` of one fixed axis.
    """
    with hfnative.checking():
        column = _reader_column(reader, value)
        if column is None or not _histogram(histogram) or not _filled_alike(histogram):
            return False
    start, stop = max(reader.GetCurrentEntry() + 1, reader._begin), reader._stop()
    if stop > start:
        values = reader.GetTree()._batch._source()[column].array(start, stop)
        histogram.Fill(np.asarray(values, dtype=np.float64))
        reader.SetEntry(stop - 1)
    reader.SetEntry(max(start, stop))
    return True


#: The entries a fused loop writes or reads at a time: four million of them, which is 32 MB
#: of doubles. A drawn array and an accumulated one are each that size, so a loop of a
#: quarter of a billion turns costs tens of megabytes of memory rather than gigabytes.
BULK_CHUNK = 1 << 22


def _bulk_writer(writer: Any) -> bool:
    """A writer whose entries a fused loop may hand over as arrays - ROOT's own, uncommitted,
    with no update in progress and exactly one field per column it will be given."""
    from ...pyroot.ntuple.writing import RNTupleWriter

    if type(writer) is not RNTupleWriter or writer._committed:
        return False
    return not writer._sink.closed and not writer._model._updating


def _held_by(cell: Any) -> Any:
    """What a fill loop's assignment target holds: the field's value itself.

    A field is written through the pointer ``MakeField`` answered - ``p.value = x`` - and
    the emitted loop names the reference it was bound to, which is an ``ItemRef`` at that
    pointer, so the object to look for is what it points at.
    """
    from pycxx.std.cells import ItemRef

    return cell.container if isinstance(cell, ItemRef) else cell


def _cell_columns(writer: Any, cells: tuple[Any, ...]) -> list[str] | None:
    """The fields the cells are, when every field of the model is one of them and every one
    is a ``double`` - the one number this writes as it is, unrounded and unconverted."""
    values = writer.GetModel().GetDefaultEntry().values()
    fields = writer._model.fields()
    found: list[str] = []
    for cell in cells:
        held = _held_by(cell)
        name = next((name for name, value in values.items() if value is held), None)
        if name is None or name in found:
            return None
        if fields[name].kind().cxx != "double":
            return None
        found.append(name)
    return found if sorted(found) == sorted(values) else None


def _bulk_ntuple_names(
    writer: Any, count: int, random: Any, draw: str, cells: tuple[Any, ...],
    sums: tuple[Any, ...],
) -> list[str] | None:
    """Validate a bulk ntuple fill and return its field names, or ``None`` if ineligible."""
    if type(count) is not int or count < 1:
        return None
    if draw != "Rndm" or not _random_array(random):
        return None
    with hfnative.checking():
        if not _bulk_writer(writer):
            return None
        names = _cell_columns(writer, cells)
    return None if names is None or len(sums) == 0 else names


def fill_ntuple_bulk(
    writer: Any, count: int, random: Any, draw: str, cells: tuple[Any, ...],
    sums: tuple[Any, ...],
) -> tuple[tuple[float, ...], tuple[float, ...]] | None:
    """``for (i…) { x = rnd.Rndm(); total += x; ntuple->Fill(); }`` at once.

    Every turn's draw is drawn at once, ``RndmArray``'s ``n`` numbers being the stream's
    next ``n`` in order, and the whole array is one fill of the ntuple - so a quarter of a
    billion turns are written without a turn of Python for each. ``cells`` are what the
    loop assigns the draw to and ``sums`` the running totals it adds the draw to; the sums
    are added up in the order the loop adds them (``np.add.accumulate``, never ``np.sum``,
    which pairs its adds and rounds differently), so a checksum reads back the same.

    The answer is the last value drawn, one per cell, and the totals; ``None``, before
    anything is written, when the loop must run as written: a writer that is not ROOT's
    own, a field that is not one ``double``, or a draw this does not know the bulk form of.
    """
    names = _bulk_ntuple_names(writer, count, random, draw, cells, sums)
    if names is None:
        return None
    totals = [float(total) for total in sums]
    last = 0.0
    drawn_at = 0
    while drawn_at < count:
        step = min(count - drawn_at, BULK_CHUNK)
        drawn = np.empty(step, dtype=np.float64)
        random.RndmArray(step, drawn)
        writer._fill_bulk(dict.fromkeys(names, drawn), step)
        for index, total in enumerate(totals):
            totals[index] = float(_added_in_order(total, drawn))
        last = float(drawn[-1])
        drawn_at += step
    return (tuple(last for _ in cells), tuple(totals))


def _random_array(random: Any) -> bool:
    """A ROOT random generator's own ``RndmArray(n, a)``: ``n`` draws into ``a``, in the
    stream's order, which is what ``n`` calls of ``Rndm()`` would have been - so that one
    draw of one value and a draw of an array are the same stream. A generator that
    overrides it draws its own way, and the loop runs as written."""
    from ...pyroot.core.randoms import TRandom

    if not isinstance(random, TRandom):
        return False
    drawn = TRandom.RndmArray
    return _canonical(random, "RndmArray", (drawn.__module__, drawn.__qualname__))


def _added_in_order(total: float, values: np.ndarray[Any, Any]) -> np.float64:
    """``total`` with each of ``values`` added to it in turn, to the last bit.

    ``np.add.accumulate`` adds one at a time in order, as ``total += x`` does, where
    ``np.sum`` pairs its adds and rounds to a different last bit - the difference a
    checksum compared with the one written would see.
    """
    started = np.empty(len(values) + 1, dtype=np.float64)
    started[0] = total
    started[1:] = values
    return np.add.accumulate(started)[-1]


def sum_view_entries(view: Any, entries: Any, total: Any) -> float | None:
    """``for (i : reader.GetEntryRange()) total += view(i);`` at once: the field's own
    numbers, added in their order, from ``total``.

    ``None`` when the loop must run as written: a view that is not ROOT's own, one that
    stores its values into memory a program lent it, a read the metrics count, a value the
    view converts to another type, or a range that is not every entry of it.
    """
    from ...pyroot.ntuple.reading import RNTupleView

    if type(view) is not RNTupleView or type(entries) is not range or entries.step != 1:
        return None
    column = _view_column(view, entries)
    if column is None:
        return None
    added = float(total)
    for start in range(entries.start, entries.stop, BULK_CHUNK):
        part = column[start : min(start + BULK_CHUNK, entries.stop)]
        added = float(_added_in_order(added, part))
    if len(entries):
        view._value = _plain_number_at(column, entries.stop - 1)
    return added


def _view_is_plain(view: Any, reader: Any) -> bool:
    """Whether ``view`` reads plain numbers directly without bound storage or metrics."""
    if view._void or view._bound is not None or view._owned is not None:
        return False
    return not reader._metrics.metrics._enabled and view._plain is not None


def _view_column(view: Any, entries: range) -> Any:
    """The whole column a view of one number reads, when the view hands out what it holds."""
    reader = view._reader
    if type(entries) is not range or entries != range(reader.GetNEntries()):
        return None
    if not _view_is_plain(view, reader):
        return None
    column = reader.column(view._name)
    return column if type(column) is np.ndarray and column.dtype.type is view._plain else None


def _plain_number_at(column: np.ndarray[Any, Any], entry: int) -> Any:
    """The value the view's last read would have left in it: the number, as a Python one."""
    return column.item(entry)
