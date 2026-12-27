"""``ROOT.RDataFrame``: xrdroot's ``RDataFrame``, taking and giving back PyROOT's objects.

The frame itself is :class:`xrdroot.RDataFrame`, which already has ROOT's
methods and runs ROOT's C++ expressions over whole batches. What this adds is
the boundary: a frame is made from a ``TTree`` or ``TChain`` of
:mod:`xrdroot.pyroot.trees` as well as from files, a result's value is handed
back as the PyROOT object ``core`` wraps it in, ``AsNumpy`` gives its dict at
once as PyROOT's does - a NumPy array for each entry of a collection - and
``RDF.FromNumpy`` makes a frame of a dict of arrays.
"""

from __future__ import annotations

import functools
import glob
import inspect
import os
import re
import time
from collections.abc import Callable, Iterable, Iterator
from typing import Any, NoReturn
from weakref import WeakKeyDictionary

import numpy as np

from ... import rdf as _rdf
from ...cppstd.containers import string as StdString
from ...errors import UnsupportedFeatureError
from ...hist import Histogram
from ...rdf.report import Display as RDisplay
from ...rdf.tabular import Columns
from ...rdf.types import Description as _Description
from ...stdio import unflushed
from ...tree import Group, Jagged, TTree
from ..binding import bind, bind_result
from ..core.messages import message
from ..core.objects import typed
from ..stl import is_vector
from ..trees import hooks
from . import naming
from .asnumpy import AsNumpyResult, column
from .datasources import (
    RCsvDS,
    RLazyDS,
    RSqliteDS,
    csv_source,
    lazy_source,
)
from .entrywise import overloaded, per_entry
from .experimental import Experimental
from .helpers import Not, PassAsVec
from .histmodels import MODELLED, is_braces, of_braces, of_histogram, weighted_by_type
from .jitted import JIT_METHODS, early, refused_assignment, refused_undictionaried, retried
from .ntuplesource import RNTupleDS
from .readers import UNBOUNDED, RDataSource, RTrivialDS
from .savegraph import save_graph
from .snapshot import ESnapshotOutputFormat, RSnapshotOptions

__all__ = ["RDataFrame", "RInterface", "RResultPtr", "RDisplay", "RDF"]

#: A default argument ROOT's own headers give a value: ``Aggregate`` given no initial value at
#: all, which is not the same as one given ``0``.
_NO_START: Any = object()


class _Accumulator:
    """``T &acc``: the cell a translated aggregator writes its total through.

    ROOT's ``Aggregate`` takes the accumulator by reference, so
    ``[](int &acc, int x) { acc += x; }`` is the shape of every aggregator its own tests
    write, and the translation of that parameter reads and writes ``acc.value``. The total
    is what the cell holds when the batch is folded, never the cell itself: a merger of
    ROOT's takes two ``U``s, as the fold of one batch takes the number it began at.

    Which aggregators those are is read off the names its body mentions, so one that only
    *reads* a member called ``value`` - ``[](float acc, Row r) { return acc + r.value; }`` -
    is folded through a cell as well; the cell therefore adds as the number in it does, in
    either order, and such an aggregator is still the one C++ wrote.
    """

    __slots__ = ("value",)

    def __init__(self, value: Any) -> None:
        self.value = value

    def __add__(self, other: Any) -> Any:
        return self.value + other

    __radd__ = __add__


def _accumulated(aggregator: Any) -> Any:
    """An aggregator as the batch-at-a-time loop calls it: ROOT calls one once for each entry,
    with the accumulator as it stands - ``std::plus<int>`` adds one value to one, it does not
    add a whole column to a number - so a batch is folded entry by entry, in order, and the
    total is the one the aggregator returns where it returns one.

    An aggregator that returns nothing is ROOT's ``void(U &, T)``: it has written its total
    through the accumulator it was given, which for a class - a ``TGraph`` a macro fills - is
    the object itself, so the accumulator is the one it was.
    """

    by_reference = "value" in getattr(getattr(aggregator, "__code__", None), "co_names", ())
    signature: tuple[Any, ...] = getattr(aggregator, "__cpp_parameters__", ())
    cxx = signature[1][0] if len(signature) == 2 else None

    def _entry(value: Any) -> Any:
        if cxx and isinstance(value, (dict, list)):
            from ..ntuple.fields import field_type

            return field_type(cxx).value(value)
        return value

    def fold(acc: Any, values: Any) -> Any:
        if not by_reference:
            for value in values:
                made = aggregator(acc, _entry(value))
                acc = acc if made is None else made
            return acc
        cell = _Accumulator(acc)
        for value in values:
            made = aggregator(cell, _entry(value))
            cell.value = cell.value if made is None else made
        return cell.value

    return fold


def _file_of(value: Any) -> str | None:
    """``RDataFrame(treename, TFile*)``: the file of a ROOT file object given as a source, by
    its path - which is what ROOT reads, the object being the open file."""
    from ..core.files import TFile

    return str(value.GetName()) if isinstance(value, TFile) else None


def _unwrapped(value: Any) -> Any:
    """What xrdroot takes for a PyROOT argument: a tree's own, a list for a vector of names."""
    if isinstance(value, (RDataFrame, RResultPtr)):
        return value._inner
    path = _file_of(value)
    if path is not None:
        return path
    if hasattr(value, "_xrd"):
        return value._xrd
    if is_vector(value):
        return [str(each) for each in value]
    if isinstance(value, StdString):
        return str(value)  # one name - a tree's, a file's, a column's - and not its letters
    return value


def _no_columns(helper: Any) -> None:
    """Refuse a helper ROOT refuses when ``Book`` is given no column list.

    ``CallCreateActionWithoutColsIfPossible`` lets a helper be booked with no columns only
    when its ``Exec`` can be called with none of them - the slot alone - and raises a
    ``std::logic_error`` for any other, whose sentence names the helper's type. A helper
    filled a column at a time (a RooFit one) has no ``Exec`` to be asked about.
    """
    run = getattr(helper, "Exec", None)
    if run is None:
        return
    try:
        parameters = inspect.signature(run).parameters.values()
    except (TypeError, ValueError):  # the runtime's own function, whose signature Python has not
        return
    given = [one for one in parameters
             if one.default is inspect.Parameter.empty
             and one.kind in (one.POSITIONAL_ONLY, one.POSITIONAL_OR_KEYWORD)]  # fmt: skip
    if len(given) > 1:
        raise RuntimeError(
            "An action was booked with no input columns, but the action requires columns! "
            f"The action helper type was {type(helper).__name__}"
        )


def _listed(name: Any) -> str | None:
    """A column as ``GetColumnNames`` lists it, or ``None`` for one ROOT keeps to itself: the
    size columns a data source derives, which ``#var`` asks for by another name, and the
    ``tdfDummy_`` column the loop manager makes for a loop it runs itself."""
    text = str(name)
    if text.startswith(SIZE_COLUMNS) or text == DUMMY_COLUMN:
        return None
    return text


def _file_count(source: Any) -> int:
    """Count the input paths without opening files or booking an event loop."""
    from ...rdf.patchwork import Patched
    from ...rdf.sources import Joined, Table
    from .ntuplesource import RNTupleSource

    source = getattr(source, "main", source)
    if isinstance(source, RNTupleSource):
        return _file_count(source.source)
    if isinstance(source, Joined):
        return len(source.targets)
    if isinstance(source, Patched):
        return len(source.parts)
    if isinstance(source, Table):
        if hasattr(source.table, "files"):
            return len(source.table.files)
        return int(source._file() != "<file>")
    return int(source.data_source in ("RCsv", "RSqliteDS"))


class RDFDescription(_Description):
    """``RDFDescription``: what ``Describe`` gives, whose ``Print`` writes to ``std::cout`` and
    ends no line with ``std::endl``: its text waits for whatever flushes the stream next."""

    _nfiles = 0

    def GetNFiles(self) -> int:
        return self._nfiles

    @classmethod
    def _of(cls, plain: _Description) -> RDFDescription:
        made = str.__new__(cls, plain)
        made.brief = plain.brief
        return made

    def Print(self, shortFormat: bool = False) -> None:
        from ...cppstd.streams import cout

        with unflushed():
            cout.write(self.AsString(shortFormat))


def _wrapped(value: Any) -> Any:
    """What a PyROOT script is given back for what xrdroot returned."""
    if isinstance(value, _rdf.RDataFrame):
        return RDataFrame._of(value)
    if isinstance(value, _Description):
        return RDFDescription._of(value)
    if isinstance(value, _rdf.Result) or hasattr(value, "IsReady"):
        return RResultPtr(value)  # a booked result, or a booked Snapshot
    return value


#: The standard containers ``Take<V, U>`` may name for the collection it gives, as C++ names
#: them; anything else is ROOT's default, ``std::vector<V>``.
CONTAINERS = ("vector", "deque", "list", "forward_list")


def _container(kinds: tuple[str, ...], std: Any) -> Any:
    """The container ``Take`` was asked for: ``Take<V, U>`` gives a ``U`` - a vector,
    deque, list or forward list of ``V`` - and ``Take<V>`` a ``std::vector<V>``."""
    outer = kinds[1] if len(kinds) > 1 else "std::vector"
    named = next((name for name in CONTAINERS if re.search(rf"std::{name}\b", outer)), "vector")
    return getattr(std, named)


def _default_of(kind: str) -> Any:
    """ROOT's ``T()`` for a column's C++ type: what ``Reduce(f, column)`` starts at.

    ``Reduce(F f, columnName)`` is ``Reduce(f, columnName, T())`` with ``T`` the callable's
    return type, which for a reduction of one column is the column's own: an empty
    ``std::string``, not the ``0`` a sum of numbers starts at. Without it, adding the first
    text to an integer is what the accumulator does - and a test's ``a + b`` fails on it.
    """
    from ..stl import std

    inner = kind.removeprefix("std::vector<").removesuffix(">")
    if kind == "std::string" or kind == "string":
        return ""
    if kind.startswith("std::vector<") and kind.endswith(">"):
        return std.vector[inner]()
    if kind == "bool":
        return False
    return 0.0 if kind in ("double", "float") else 0


#: A C++ type name written as a class is: ``TGraph``, ``ROOT::Math::PtEtaPhiMVector``. A
#: lower-case bare name is a fundamental type or one of the standard library's templates, and
#: a name with template arguments is more than a default value can be made of here.
CLASS_NAME = re.compile(r"(?:[A-Za-z_]\w*::)*[A-Z]\w*")


def _class_default(kind: str) -> Any:
    """``T()`` of a class's name: the object ROOT's default constructor makes of it.

    A name that is no class of the namespace's - a number, a template instance, one this kit
    has no class for - is ``None``: there is no default value to make of it here.
    """
    bare = re.sub(r"\b(?:const|volatile)\b", "", kind).replace("&", "").replace("*", "")
    bare = bare.strip()
    if not CLASS_NAME.fullmatch(bare):
        return None
    from ... import pyroot

    found = getattr(pyroot, bare, None)
    return None if found is None else found()


def _accumulator_start(aggregator: Any) -> Any:
    """ROOT's ``U()`` for an aggregator: the default value of the type its accumulator is
    declared with, as ``__cpp_parameters__`` keeps the parameters' C++ types.

    ``Aggregate(U f(U, T), ...)`` begins every slot at ``U()``, so an aggregator that fills a
    ``TGraph`` begins at ``TGraph()``; one of numbers begins at the nought they add up. An
    aggregator that is no translation of a macro's - ``std::plus<int>`` written in Python -
    carries no types, and the nought is the accumulator of every arithmetical one.
    """
    declared = getattr(aggregator, "__cpp_parameters__", ())
    if not declared:
        return 0
    kind = str(declared[0])
    made = _class_default(kind)
    return _default_of(kind) if made is None else made


def _row_of(value: Any, kind: str) -> Any:
    """One row of a collection column as the ``std::vector`` the column declares.

    The engine hands a collection's row as the NumPy array it read, or as a list, and a
    callable that ROOT's ``Reduce`` folds asks a row for ``.begin()`` and ``.insert()`` -
    the ``std::vector``'s calls - so a collection's rows are given as ROOT holds them. A
    row that is already a container of ROOT's is left alone, and so is a scalar.
    """
    from ..stl import std

    if not isinstance(value, (list, tuple, np.ndarray)):
        return value
    return std.vector[kind.removeprefix("std::vector<").removesuffix(">")](value)


def _folded(function: Any, kind: str) -> Any:
    """``function`` given every value of a collection column as ROOT gives it: the row's own
    ``std::vector``, so that adding a row to the accumulator is the C++ ``insert`` it is."""
    if not kind.startswith("std::vector<"):
        return function

    def fold(accumulated: Any, row: Any) -> Any:
        return function(_row_of(accumulated, kind), _row_of(row, kind))

    return fold


#: A C++ container's name and the type it holds: ``ROOT::VecOps::RVec<int>`` holds an
#: ``int``, and ``std::vector<std::vector<float>>`` another container.
CONTAINER_OF = re.compile(r"^(?:[A-Za-z_]\w*::)*(vector|RVec)\s*<(.*)>$")

#: ROOT's ``RVec`` typedefs, which spell no template argument at all.
RVEC_ALIASES = {"RVecB": "bool", "RVecC": "char", "RVecD": "double", "RVecF": "float",
                "RVecI": "int", "RVecL": "long", "RVecLL": "long long",
                "RVecU": "unsigned int", "RVecUL": "unsigned long",
                "RVecULL": "unsigned long long"}  # fmt: skip


def _element_of(kind: str) -> tuple[str, str] | None:
    """The container a C++ type names and what it holds, or ``None`` for a type of one value.

    ROOT's typedefs of an ``RVec`` (``ROOT::VecOps::RVecI``) hold the numbers themselves,
    and name their element as the type the numbers are.
    """
    found = CONTAINER_OF.match(kind.strip())
    if found is not None:
        return found.group(1), found.group(2).strip()
    alias = RVEC_ALIASES.get(kind.strip().rsplit("::", 1)[-1])
    return None if alias is None else ("RVec", alias)


def _held(container: str, element: Any) -> Any:
    """The class a container of ``element`` is: ROOT's ``RVec``, or a ``std::vector``."""
    from ..stl import std
    from .rvec import RVec

    return RVec[element] if container == "RVec" else std.vector[element]


def _leaf_class(leaf: Any) -> Any:
    """What one value at the bottom of nested rows is: the numpy dtype, or a ``std::string``."""
    return "string" if getattr(leaf, "kind", "i") in "OUS" else leaf


def _is_container(kind: str) -> bool:
    """Is a C++ type a run of values - a ``std::vector``, an ``RVec``, or a typedef of one?"""
    return _element_of(kind) is not None


def _row_type(kind: str, leaf: Any) -> Any:
    """The class one row of a ``Take<V>`` is, when ``V`` is a container of containers: the
    ``RVec<RVecI>`` a ``Take<RVec<RVecI>>`` gives, down to the dtype of the numbers."""
    named = _element_of(kind)
    if named is None:
        return _leaf_class(leaf)
    container, element = named
    return _held(container, _row_type(element, leaf))


def _as_run(kind: str, value: Any, leaf: Any) -> Any:
    """``value`` as C++ holds the type ``kind``: a run of numbers in one container, and a run
    of runs in that container of the ones its elements are, down to the numbers."""
    named = _element_of(kind)
    if named is None:
        return value
    items = list(value) if isinstance(value, (list, tuple, np.ndarray)) else [value]
    container, element = named
    return _held(container, _row_type(element, leaf))(
        [_as_run(element, item, leaf) for item in items])


def _nested_dtype(values: Any) -> Any:
    """The dtype the numbers at the bottom of one batch of nested rows are."""
    found = values
    while isinstance(found, (list, tuple)) and found:
        found = found[0]
    return np.asarray(found).dtype


def _row_class(kinds: tuple[str, ...], dtype: Any) -> Any:
    """The class one row of a ``Take`` is: ``std::vector<V>``, or the ``RVec<V>`` its
    template argument names.

    ROOT's ``Take<RVecF>`` is a ``std::vector<RVecF>``, so each row is an ``RVecF`` - a
    collection whose ``==`` is the elementwise comparison ``All(row == other)`` needs, where
    a ``std::vector``'s is one predicate of the two.
    """
    from ..stl import std

    if kinds and "RVec" in kinds[0]:
        from .rvec import RVec

        return RVec[dtype]
    return std.vector[dtype]


def _vector_of(values: Any, kinds: tuple[str, ...] = ()) -> Any:
    """What ``Take`` gives back: the container of a column - numbers, or strings - as
    ROOT's does, so that ``Take['string']('name').at(0)`` reads one.

    ``Take<V>`` gives ``std::vector<V>``, so a column of *vectors* asked for as
    ``Take<std::vector<bool>>`` is a vector of vectors: each row a ``std::vector`` of its own,
    or an ``RVec`` when that is the ``V`` asked for. That is what ROOT's value is, and it is
    where ``vec.size()`` and ``vec[0].size()`` both answer - the ``Jagged`` a row arrives in
    is a NumPy array, whose ``size`` is a number and not a call. A column of fixed-size C
    arrays arrives as one array per row and is given the same way, and ``Take<V,
    std::deque<V>>`` is a deque of those rows.
    """
    converted = _numeric_vector(values, kinds)
    if converted is not values:
        return converted
    if kinds and isinstance(values, list):
        return _typed_rows(values, kinds[0])
    return values


def _row_dtype(values: Any) -> Any:
    """Element dtype for a ``Jagged`` or 2-D array of collection rows, else ``None``."""
    if isinstance(values, Jagged):
        return values.content.dtype
    if isinstance(values, np.ndarray) and values.ndim == 2:
        return values.dtype
    return None


def _take_nested(values: Any, kinds: tuple[str, ...], std: Any) -> Any:
    """Convert nested collection rows or string lists for a typed ``Take``."""
    named = _element_of(kinds[0])
    if named is not None and _is_container(named[1]) and isinstance(values, list):
        # ``Take<RVec<RVecI>>`` of a column of collections of collections: each row is a
        # container of the containers its elements are, which one level does not give - and
        # ``row.size()`` and ``row[0].size()`` both answer only then.
        dtype = _nested_dtype(values)
        if dtype.kind != "O":
            rows = _row_type(kinds[0], dtype)
            return _container(kinds, std)[rows]([_as_run(kinds[0], row, dtype) for row in values])
    if kinds[0] in ("std::string", "string") and isinstance(values, list):
        # A frame over a tree gives its strings as a plain list, which is no ROOT value:
        # Take<std::string> of one is the vector of strings ROOT's is, `.size()` and all.
        return _container(kinds, std)["string"](values)
    return values


def _take_collection(values: Any, kinds: tuple[str, ...], std: Any) -> Any:
    """Convert collection, nested-collection or string-list rows for a typed ``Take``."""
    dtype = _row_dtype(values)
    if dtype is not None:
        rows = _row_class(kinds, dtype)
        return _container(kinds, std)[rows]([rows(row) for row in values])
    return _take_nested(values, kinds, std)


def _vector_1d(values: np.ndarray[Any, Any], std: Any) -> Any:
    """Convert a 1-D numeric or string NumPy array into a ``std::vector``."""
    if values.dtype.kind in "biuf":
        return std.vector[values.dtype](values)
    if values.dtype.kind in "OUS" and all(isinstance(v, str) for v in values):
        return std.vector["string"](values)  # a column of strings, not of rows
    return values


def _numeric_vector(values: Any, kinds: tuple[str, ...] = ()) -> Any:
    from ..stl import std

    if kinds:
        converted = _take_collection(values, kinds, std)
        if converted is not values:
            return converted
    if isinstance(values, np.ndarray) and values.ndim == 1:
        return _vector_1d(values, std)
    return values


def _typed_rows(values: Any, cxx: str) -> Any:
    """Restore a typed row for each entry, including vectors of records."""
    from ..stl import std
    from .rvec import RVec

    if isinstance(values, list):
        from ..ntuple.fields import field_type

        if values and not isinstance(values[0], (list, dict, np.ndarray, str, StdString, bytes)):
            return values
        kind = field_type(cxx)
        return std.vector[kind.cxx]([kind.value(row) for row in values])
    factory = RVec if "RVec" in cxx else std.vector
    inner = factory[values.content.dtype]
    return std.vector[inner]([inner(row) for row in values])


class OfResults:
    """What compares with a result pointer as one thing at a result does with another, and
    never with the pointer's value: an ``RResultHandle`` (see :mod:`.handles`), which C++
    makes of the pointer before it compares the two."""


def _type_name(inner: Any, name: str) -> str:
    """What ROOT's ``GetColumnType`` answers for a column: the engine's spelling, or - for a
    branch of objects, whose own answer is the ``std::string`` of an unknown type - the class
    its record names, which a jitted function of it takes as a parameter's type."""
    text = _column_named(inner, name)
    kind = str(inner.GetColumnType(text))
    if kind != "std::string":
        return kind
    branch = _source_branch(inner._graph, inner._columns[text])
    if isinstance(branch, Group) and branch.record.branches:
        # A base branch names its enclosing class. Its children name the base.
        return str(branch.record.branches[0].classname or kind)
    named = getattr(branch, "record", None)
    if named is None or not named.classname or named.classname in ("string", "std::string"):
        return kind  # a ``std::string`` branch's own answer is the type itself
    return str(named.classname)


class _TypedEngine:
    """The engine's frame, answering ``GetColumnType`` as this layer answers it: a column of a
    class the engine has lost the type of is a parameter of that class to a jitted function."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def GetColumnType(self, name: str) -> str:
        return _type_name(self._inner, name)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _source_branch(graph: Any, column: Any) -> Any:
    """Follow an alias to its branch without mistaking a redefinition for the original."""
    from ...rdf.graph import SourceColumn, plain

    source = plain(column)
    if not isinstance(source, SourceColumn):
        return None
    tree = _rdf._schema(getattr(graph.source, "table", None))
    if isinstance(tree, TTree):
        return tree.branches.get(tree.qualified.get(source.name, source.name))
    return None


def _check_take(result: Any) -> None:
    """A column reader copies the rows of a split clones array into its result vector."""
    from ..core.messages import Warning

    for argument in getattr(getattr(result, "_action", None), "inputs", ()):
        branch = _source_branch(result._graph, argument)
        element = getattr(getattr(branch, "record", None), "element", None)
        if element and element[5] == 31:
            Warning("RTreeColumnReader::Get",
                    "Branch %s hangs from a non-split branch. A copy is being performed "
                    "in order to properly read the content.", branch.name)


def _check_histogram_types(result: Any, kinds: tuple[str, ...]) -> None:
    """A typed tree reader checks its scalar arguments when the event loop starts."""
    from ..stl import element_type

    if not kinds or getattr(getattr(result, "_action", None), "kind", None) != "Histo1D":
        return
    for kind, argument in zip(kinds, result._action.inputs, strict=False):
        branch = _source_branch(result._graph, argument)
        requested = element_type(kind)
        if branch is None or not isinstance(requested, np.dtype):
            continue
        stored = branch.typename
        if stored and re.fullmatch(r"bool|(?:u?int|float)\d+", stored) and requested != stored:
            _wrong_reader_type(branch.name, stored, kind)


def _wrong_reader_type(name: str, stored: str, requested: str) -> None:
    from ..core.messages import message

    actual = {
        "int8": "signed char", "uint8": "unsigned char", "int16": "short",
        "uint16": "unsigned short", "int32": "int", "uint32": "unsigned int",
        "int64": "long long", "uint64": "unsigned long long", "float32": "float",
        "float64": "double", "bool": "bool",
    }[stored]
    text = (f"The branch {name} contains data of type {actual}. "
            f"It cannot be accessed by a TTreeReaderValue<{requested}>")
    message("Error", "TTreeReaderValueBase::CreateProxy()", text)
    raise RuntimeError(text)


def _operand(value: Any) -> Any:
    return value.GetValue() if isinstance(value, RResultPtr) else value


class RResultPtr:
    """``RResultPtr``: a booked result; its value, when asked for, as a PyROOT object.

    ``RResultPtr<double>`` is this class whatever the result is - a result says its own
    type - and one made of nothing is ROOT's null pointer, which a
    ``std::vector<RResultPtr<double>> results(64)`` is full of until each is assigned.
    """

    def __init__(
        self, inner: Any = None, taken: bool = False, kinds: tuple[str, ...] = ()
    ) -> None:
        self._inner: Any = inner
        #: The value as it was first handed out, once it has been: the one object every
        #: later asking gives too. ROOT's pointer is at one object, so what a program
        #: changes through it - a histogram's name, a vector's elements - stays changed.
        self._given: list[Any] = []
        self._taken: bool = taken
        #: The C++ template arguments the booking named - ``Take['std::vector<bool>']`` - which
        #: say what shape the value is where the data alone would not.
        self._kinds: tuple[str, ...] = kinds
        if isinstance(inner, RResultPtr):
            # ``RResultPtr<TH1>(pointer)``: another pointer at the same result and object
            self._inner, self._given = inner._inner, inner._given
            self._taken, self._kinds = inner._taken, inner._kinds

    #: C++'s ``*booked`` reads its value through the macro runtime's cell protocol.
    _cint_cell = True

    def __class_getitem__(cls, kind: Any) -> type[RResultPtr]:
        return cls

    def _cint_move(self) -> RResultPtr:
        """Transfer ownership to a new ``RResultPtr`` and leave this pointer null."""
        moved = RResultPtr(self)
        self._inner = None
        self._given = []
        return moved

    def __deepcopy__(self, memo: dict[int, Any]) -> RResultPtr:
        """A copy points at the same result, as a copied ``RResultPtr`` shares ROOT's: a
        container holding its elements by value - ``results[i] = frame.Mean("x")`` - keeps
        the booked result, and not a second frame that would run its own loop."""
        return self

    @property
    def value(self) -> Any:
        return self.GetValue()

    def __repr__(self) -> str:
        return repr(self._inner)

    def GetValue(self) -> Any:
        """The value, the same object every time it is asked for; a histogram in
        ``gStyle``'s attributes, as ``TH1``'s constructor gives the one ROOT fills. A null
        pointer has none, and says so in the words of ROOT's ``std::runtime_error``."""
        if not self._given:
            result = self._booked()
            _check_histogram_types(result, self._kinds)
            if self._taken:
                _check_take(result)
            try:
                value = result.GetValue()
            except Exception as why:
                # The engine keeps the error on the result so a second read raises it
                # again; its traceback would hold this frame, the result and the
                # frame's source in a cycle that only cyclic collection breaks.
                why.__traceback__ = None
                if isinstance(why, FileNotFoundError):
                    graph = getattr(result, "_graph", None)
                    raise _unread(why, getattr(graph, "source", None)) from why
                if isinstance(why, LookupError):
                    raise _missing_entry(getattr(result, "_action", None), why) from why
                raise _refused_shape(getattr(result, "_action", None), why) from why
            self._given.append(self._shown(value))
            bind(type(self._given[0]))
            _draw_progress(result)
        return self._given[0]

    def _booked(self) -> Any:
        if self._inner is None:
            raise RuntimeError("Trying to access the contents of a null RResultPtr.")
        return self._inner

    def _shown(self, value: Any) -> Any:
        """What the loop made, as the PyROOT object of the type that was booked, its axes
        titled where ROOT titles them."""
        found = _as_named(self._inner, self._kinds, value)
        if isinstance(found, RDisplay):
            _display_types(found, self._inner, self._kinds)
        given = presented(_vector_of(found, self._kinds) if self._taken else found)
        return _titled(getattr(self._inner, "_action", None), given)

    #: ``RResultPtr::kOnce``: a callback for one call, before the loop has read an entry.
    kOnce = 0

    def OnPartialResult(self, every: int, callback: Any) -> RResultPtr:
        """``OnPartialResult(n, callback)``: the event loop calls ``callback(result)`` after
        every ``n`` entries it reads - ``kOnce``, once before it starts - with the result as
        it stands then. ROOT hands over the object it is filling; this is one filled so far,
        which stays as it was when the loop goes on."""
        self._booked().OnPartialResult(int(every), lambda value: callback(self._shown(value)))
        return self

    def OnPartialResultSlot(self, every: int, callback: Any) -> RResultPtr:
        """The same, calling ``callback(slot, result)``: of every slot's own result in ROOT,
        and here of the one slot that does the work."""
        self._booked().OnPartialResultSlot(
            int(every), lambda slot, value: callback(slot, self._shown(value))
        )
        return self

    def GetPtr(self) -> Any:
        """The pointer to the value, the loop run for it first; a null pointer's is null,
        and asking for it is no error - ``EXPECT_EQ(r.GetPtr(), nullptr)``."""
        return None if self._inner is None else self.GetValue()

    GetSharedPtr = GetPtr

    def IsReady(self) -> bool:
        return self._inner is not None and bool(self._inner.IsReady())

    def __bool__(self) -> bool:
        """``explicit operator bool``: does it point at a result?"""
        return self._inner is not None

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.GetValue(), name)

    def __float__(self) -> float:
        return float(self.GetValue())

    def __int__(self) -> int:
        return int(self.GetValue())

    def __add__(self, other: Any) -> Any:
        return self.GetValue() + _operand(other)

    def __radd__(self, other: Any) -> Any:
        return _operand(other) + self.GetValue()

    def __sub__(self, other: Any) -> Any:
        return self.GetValue() - _operand(other)

    def __rsub__(self, other: Any) -> Any:
        return _operand(other) - self.GetValue()

    def __mul__(self, other: Any) -> Any:
        return self.GetValue() * _operand(other)

    def __rmul__(self, other: Any) -> Any:
        return _operand(other) * self.GetValue()

    def __truediv__(self, other: Any) -> Any:
        return self.GetValue() / _operand(other)

    def __rtruediv__(self, other: Any) -> Any:
        return _operand(other) / self.GetValue()

    def __mod__(self, other: Any) -> Any:
        return self.GetValue() % _operand(other)

    def __rmod__(self, other: Any) -> Any:
        return _operand(other) % self.GetValue()

    def __floordiv__(self, other: Any) -> Any:
        return self.GetValue() // _operand(other)

    def __rfloordiv__(self, other: Any) -> Any:
        return _operand(other) // self.GetValue()

    def __index__(self) -> int:
        return int(self.GetValue())

    def __iter__(self) -> Iterator[Any]:
        values: Iterable[Any] = self.GetValue()
        return iter(values)

    def __len__(self) -> int:
        return len(self.GetValue())

    def __getitem__(self, key: Any) -> Any:
        return self.GetValue()[key]

    def __setitem__(self, key: Any, value: Any) -> None:
        """``(*result)[i] = v``, and what an algorithm given ``result->begin()`` writes -
        ``std::sort`` of a ``Take``'s vector: into the value, which the pointer points at."""
        self.GetValue()[key] = value

    def __str__(self) -> str:
        return str(self.GetValue())

    def __eq__(self, other: object) -> bool:
        """ROOT's two ``operator==``: with ``nullptr`` - is it null? - and with another
        pointer - are they at one result? Neither runs the loop. With anything else it is
        ``*count == n`` in a macro: the value compared, as C++ compares what it points at."""
        if other is None:
            return self._inner is None
        if isinstance(other, RResultPtr):
            return self._inner is other._inner
        if isinstance(other, OfResults):
            return NotImplemented
        return bool(self.GetValue() == other)

    def __ne__(self, other: object) -> bool:
        if other is None or isinstance(other, RResultPtr):
            return not self == other
        if isinstance(other, OfResults):
            return NotImplemented
        return bool(self.GetValue() != other)

    def __lt__(self, other: Any) -> bool:
        return bool(self.GetValue() < other)

    def __le__(self, other: Any) -> bool:
        return bool(self.GetValue() <= other)

    def __gt__(self, other: Any) -> bool:
        return bool(self.GetValue() > other)

    def __ge__(self, other: Any) -> bool:
        return bool(self.GetValue() >= other)

    __hash__ = None  # type: ignore[assignment]


#: The actions whose result is of the type their template names - ``Sum<float>`` is a
#: ``float`` - and a ``double`` when they name none and ROOT reads the column's type itself.
NAMED = frozenset({"Sum", "Min", "Max"})

#: The C++ types of a real number, as a booking names one - or names a collection of.
REAL = re.compile(r"\b(double|float|Double_t|Float_t|Double32_t|Float16_t)\b")


#: ROOT's ``std::runtime_error`` for a ``Stats`` told the type of one column and not of the
#: other: what was explicit, and what it had then to infer.
STATS_ONE_TYPE = (
    "The {} column type is explicit, while the {} is specified to be inferred. This case is "
    "not supported: please specify both types or none."
)


def _check_stats(kinds: tuple[str, ...], given: list[Any]) -> None:
    """ROOT refuses ``Stats`` of a value and a weight column when only one of the two types was
    named - ``Stats<ULong64_t>(\"v\", \"one\")`` - since the type it then has to infer for the
    other column is one its ``Fill`` cannot be compiled for."""
    if len(kinds) == 1 and len(given) > 1:
        raise RuntimeError(STATS_ONE_TYPE.format("value", "weight "))


def _as_named(inner: Any, kinds: tuple[str, ...], found: Any) -> Any:
    """A ``Min``, ``Max`` or ``Sum`` as the number ROOT's is: a ``double`` when the booking
    named no type - whatever the column holds, so a ``Max`` of ``int`` prints as
    ``2.55968e+08`` - and when the type it named is one, or a collection of them."""
    kind = str(getattr(getattr(inner, "_action", None), "kind", ""))
    if kind not in NAMED or not isinstance(found, int):
        return found
    return float(found) if not kinds or REAL.search(kinds[0]) else found


#: The actions whose value is a ``TGraph``: ROOT titles each axis with the column it plots.
GRAPHS = frozenset({"Graph", "GraphAsymmErrors"})


def _titled(action: Any, found: Any) -> Any:
    """A booked graph's axes named after the columns it plots, as ROOT's are - the first
    column along x, the second along y - which ROOT's own graph action sets and the engine's
    has no reason to know."""
    if getattr(action, "kind", None) not in GRAPHS or not hasattr(found, "GetXaxis"):
        return found
    across, up = (column.name for column in action.inputs[:2])
    found.GetXaxis().SetTitle(across)
    found.GetYaxis().SetTitle(up)
    return found


def presented(found: Any, style: bool = True) -> Any:
    """A result's value as a PyROOT script is given it: the PyROOT object for xrdroot's, and
    a histogram - when ``style`` - in ``gStyle``'s attributes, as ``TH1``'s constructor gives
    the one ROOT fills."""
    from ...hist import Histogram
    from ..core.histcore import _in_style

    if style and isinstance(found, Histogram):
        _in_style(found)
    return _wrapped(hooks.wrap(found))


def _column(values: Any) -> Any:
    """A column as ``AsNumpy`` gives it: an array, with an array per entry of a collection."""
    if isinstance(values, Jagged):
        made = np.empty(len(values), dtype=object)
        for at in range(len(values)):
            made[at] = np.asarray(values[at])
        return made
    if isinstance(values, list) and values and not isinstance(
        values[0], (bool, int, float, str, bytes, np.generic)
    ):
        made = np.empty(len(values), dtype=object)
        for at, item in enumerate(values):
            made[at] = item
        return made
    return np.asarray(values)


#: The names C++ gives a method's parameters, which PyROOT takes as keywords, as xrdroot's
#: own: ``Display(columnList=..., nRows=15)``.
KEYWORDS = {
    "Display": {"columnList": "columns", "nRows": "rows", "nMaxCollectionElements": "elements"},
}


#: What ROOT prefixes a data source's size column with - ``R_rdf_sizeof_var``, which a frame
#: knows as ``#var`` - and the short spelling itself: no ``GetColumnNames`` lists either.
SIZE_COLUMNS = ("R_rdf_sizeof_", "#")

#: The column ROOT keeps for itself, which no listing names. It is exactly this name and not
#: a prefix: a column a macro calls ``tdfDummy`` or ``tdfDummyX`` is listed as any other.
DUMMY_COLUMN = "tdfDummy_"

#: What ROOT calls a filter a macro gave no name of its own.
UNNAMED_FILTER = "Unnamed Filter"

#: The methods that write or keep a column list, which ROOT refuses a size column in.
SIZE_REFUSING = frozenset({"Cache", "Snapshot"})

#: What a size column is prefixed with: ``#var`` is the ``R_rdf_sizeof_var`` column.
SIZE_PREFIX = "R_rdf_sizeof_"

#: ``#var`` in a column name or an expression: ROOT's shorthands for the ``R_rdf_sizeof_var``
#: column a data source offers. Only a name the frame has a size column for is rewritten, so
#: that the ``#ifdef`` of a jitted expression stays the preprocessor directive it is.
SIZE_SHORTHAND = re.compile(r"#([A-Za-z_]\w*)")

#: The actions on one column, whose name C++ takes as a ``std::string_view``.
ONE_COLUMN = frozenset({"Sum", "Mean", "Min", "Max", "StdDev", "Stats", "Take"})

#: ROOT's ``UntypedSnapshotRNTupleHelper`` destructor: a lazy ``Snapshot`` into an RNTuple
#: that was dropped before the write was ever asked for says only that, and names nothing -
#: measured on the 6.40.04 oracle beside the tree's own sentence below.
UNTRIGGERED_SNAPSHOT_RNTUPLE = "A lazy Snapshot action was booked but never triggered."

#: ROOT's ``UntypedSnapshotTTreeHelper`` destructor: a lazy ``Snapshot`` whose result was
#: dropped before the write was ever asked for says so, naming the tree it would have made.
UNTRIGGERED_SNAPSHOT = (
    "A lazy Snapshot action was booked but never triggered. The tree '%s' in output file "
    "'%s' was not %s. In case it was desired instead, remember to trigger the Snapshot "
    "operation, by storing its result in a variable and for example calling the GetValue() "
    "method on it."
)

#: ROOT's ``UntypedSnapshotTTreeHelper`` opens the output file before the loop runs and
#: stops with this sentence when the ``TFile`` it made is a zombie: a path that is not there,
#: or one the process may not write. ``TFile::TFile`` has already said why, which is the
#: ``SysError`` a macro matches on.
NOT_WRITTEN = "Snapshot: could not create output file %s"

#: Fundamental and 1-D container Python types that Numba signature inference supports.
_NUMBA_COMPATIBLE = (bool, int, float, np.generic, np.ndarray)


def _unwritable(filename: str, why: OSError) -> NoReturn:
    """The two things ROOT says of an output file it cannot create: the ``SysError`` the
    ``TFile`` constructor prints, in its own words, and the ``std::runtime_error`` the
    snapshot helper throws once the file it opened is a zombie."""
    from ..core.files import _spoken

    message("SysError", "TFile::TFile", "file %s can not be opened %s", _spoken(filename),
            os.strerror(why.errno or 0))  # fmt: skip
    raise RuntimeError(NOT_WRITTEN % filename) from why


def _probe_column_type(defined: dict[str, Any], col: str) -> None:
    """Validate that a nullary jitted column produces a Numba-compatible value type."""
    from ..stl import _Vector

    sample_fn = getattr(getattr(defined.get(col), "compute", None), "_rdf_sample_fn", None)
    if not callable(sample_fn):
        return
    sample = sample_fn()
    if not isinstance(sample, (*_NUMBA_COMPATIBLE, _Vector, list, tuple)):
        raise TypeError(
            f"Cannot infer Numba signature for column {col!r} of type "
            f"{type(sample).__name__!r}; provide an explicit @ROOT.Numba.Declare signature"
        )


def _script_define_columns(name: str, frame: Any, given: list[Any]) -> tuple[Any, ...]:
    """Return column names to validate for an undecorated PyROOT script ``Define``, else ``()``."""
    from .entrywise import is_scripts

    if name not in ("Define", "Redefine") or frame is None or len(given) < 3:
        return ()
    if not is_scripts(given[1]) or hasattr(given[1], "numba_func"):
        return ()
    return tuple(given[2]) if given[2] else ()


def _check_script_signature(name: str, frame: Any, given: list[Any]) -> None:
    """Refuse an undecorated PyROOT script callable on columns whose type cannot be inferred."""
    cols = _script_define_columns(name, frame, given)
    if not cols:
        return
    defined = getattr(frame, "_columns", {})
    for col in cols:
        _probe_column_type(defined, col)


def _display_types(display: RDisplay, result: Any, kinds: tuple[str, ...]) -> None:
    """C strings print without quotes, and a null smart pointer needs its booked type."""
    display.types.update(zip(display.columns, kinds, strict=False))
    for argument in result._action.inputs:
        branch = _source_branch(result._graph, argument)
        if branch is not None and branch.record.title.endswith("/C"):
            display.types[argument.name] = "char*"


def _display_columns(frame: Any, given: list[Any]) -> None:
    """Default displays list each friend branch once under its qualified name."""
    friends = _friend_tables(frame)
    if not friends or given:
        return
    names = frame._names(None, None, "Display")
    for alias, tree in friends:
        names.extend(f"{alias}.{col}" for col in tree.readable())
    given.append(names)


def _sized_of(value: Any, rewrite: Callable[[str], str]) -> Any:
    """Rewrite the names of one argument of a method, including inside lists and tuples."""
    if isinstance(value, str):
        return rewrite(value)
    if isinstance(value, list):
        return [_sized_of(each, rewrite) for each in value]
    if isinstance(value, tuple):
        return tuple(_sized_of(each, rewrite) for each in value)
    return value


def _sized(given: list[Any], frame: Any) -> list[Any]:
    """``#var`` as ROOT reads it: the ``R_rdf_sizeof_var`` column, in a column name as well as
    in the text of a jitted expression (``Filter("#var > 3")``).

    ROOT rewrites the shorthand wherever a column is named; a name with no size column behind
    it is left alone, which is what keeps ``#ifdef``/``#endif`` in an expression the
    preprocessor's and not a column's.
    """

    def rewritten(text: str) -> str:
        def sized(found: re.Match[str]) -> str:
            name = SIZE_PREFIX + found.group(1)
            return name if frame.HasColumn(name) else found.group(0)

        return SIZE_SHORTHAND.sub(sized, text)

    return [_sized_of(value, rewritten) for value in given]


def _refuse_size_columns(given: list[Any]) -> None:
    """ROOT's refusal of a size column asked for by name: it is written through an ``Alias`` of
    it - ``Alias("n", "#var")`` - and never as itself, so a column list naming it is an error
    in ROOT's own words."""
    columns = given[-1] if given else None
    if not isinstance(columns, (list, tuple)):
        return
    refused = [str(each) for each in columns if str(each).startswith("#")]
    if refused:
        raise RuntimeError(
            f"Column name(s) {{{', '.join(refused)}}} will be ignored. Please go through a "
            f"valid Alias to Snapshot an array size column"
        )


class _Method:
    """A frame's method, called with PyROOT's objects; ``m['double']`` - a macro's C++ template
    arguments - is the same method, since a column's type is read from the data."""

    def __init__(
        self, name: str, found: Callable[..., Any], types: tuple[str, ...] = ()
    ) -> None:
        self.name, self.found, self.types = name, found, types

    def _prepare(
        self, frame: Any, arguments: tuple[Any, ...], options: dict[str, Any]
    ) -> list[Any]:
        """Normalise arguments, apply method-specific defaults and validate column rules."""
        given = weighted_by_type(self.name, _given(self.name, arguments), self.types)
        if self.name == "Stats":
            _check_stats(self.types, given)
        if self.name == "Reduce" and len(given) == 2 and frame is not None:
            kind = str(frame.GetColumnType(given[1]))
            given = [_folded(given[0], kind), given[1], _default_of(kind)]
        if self.name in SIZE_REFUSING:
            _refuse_size_columns(given)
        else:
            given = _sized(given, frame)
        return self._prepare_calls(frame, given, options)

    def _prepare_calls(
        self, frame: Any, given: list[Any], options: dict[str, Any]
    ) -> list[Any]:
        """Apply JIT checks, Display defaults and entrywise callback wrapping."""
        if self.name in JIT_METHODS:
            refused_assignment(frame, self.name, given)
            refused_undictionaried(frame, self.name, given)
            given = early(self.name, _TypedEngine(frame), given)
        if self.name == "Display" and "columnList" not in options and "columns" not in options:
            _display_columns(frame, given)
        _check_script_signature(self.name, frame, given)
        return per_entry(self.name, overloaded(self.name, frame, given), frame)

    def __call__(self, *arguments: Any, **options: Any) -> Any:
        arguments = _bound_extra(arguments, options.pop("extra_args", None))
        frame = getattr(self.found, "__self__", None)
        given = self._prepare(frame, arguments, options)
        renamed = KEYWORDS.get(self.name, {})
        keywords = {renamed.get(key, key): _unwrapped(value) for key, value in options.items()}
        try:
            return self._result(self.found(*given, **keywords))
        except Exception as why:  # C++ the batch evaluator refuses: translated, if it can be
            naming.refused(why)
            again = retried(self.name, frame, given, why)
            if again is None:
                raise
        return self._result(self.found(*again, **keywords))

    def _result(self, found: Any) -> Any:
        """What the method gave, as PyROOT gives it: ``Take``'s value a ``std::vector``, and
        any result knowing the type its booking named - ``Sum<float>`` - which is the type
        an ``RResultHandle`` of it has to be asked for as."""
        if isinstance(found, _rdf.Result):
            found.typed = found.typed or bool(self.types)
            bind_result(self.name, self.types)
            return RResultPtr(found, taken=self.name == "Take", kinds=self.types)
        if self.name == "Snapshot" and isinstance(found, _rdf.RDataFrame):
            return SnapshotFrame._of(found)
        return _wrapped(found)

    def __getitem__(self, types: Any) -> _Method:
        """``m['double']``: the same method, remembering the type a macro asked for."""
        given = types if isinstance(types, tuple) else (types,)
        return type(self)(self.name, self.found, tuple(str(each) for each in given))


class _Booked(_Method):
    """``Book``, whose column list ROOT lets a macro leave out: ``Book<>(helper)`` reads
    every column the helper asks for, which is none, and a helper that does ask for one is
    refused as ``CallCreateActionWithoutColsIfPossible`` refuses it. Still a ``_Method`` so
    that ``Book<R>(...)`` of a macro's template argument books the same action."""

    def __call__(self, *arguments: Any, **options: Any) -> Any:
        given = list(arguments)
        if len(given) == 1:
            _no_columns(given[0])
            given.append([])
        return super().__call__(*given, **options)


class _Named(_Method):
    """A method ROOT refuses before it does anything, in words its tests read: a column's
    name that is no C++ name, that is taken, or that no column has, and a ``Range`` that
    is no span or is asked with threads (see :mod:`.naming`); and ``Redefine`` and its
    like, which it refuses a column that a variation reaches too (see :mod:`.vary`)."""

    def __call__(self, *arguments: Any, **options: Any) -> Any:
        from .vary import unvaried

        inner = self.found.__self__  # type: ignore[attr-defined]
        sized = tuple(_sized(list(arguments), inner))  # ``#var`` resolved before a name is checked
        naming.CHECKS[self.name](inner, self.name, sized)
        if self.name in ("FilterAvailable", "FilterMissing", "DefaultValueFor"):
            handled = _missing_op(inner, self.name, sized)
            if handled is not None:
                return handled
        if self.name == "Define" and len(sized) >= 2 and isinstance(sized[1], str):
            sized = _keyword_define(inner, sized)
        if self.name.startswith("Redefine"):
            unvaried(inner, sized[0] if sized else None, self.name)
        return super().__call__(*sized, **options)


#: The arguments a method is given as they are, by position: ``Aggregate``'s fourth is the
#: accumulator a macro's own aggregator begins at - a ``TGraph`` it fills - which the engine
#: hands to that function, so it must stay the object the macro wrote and not this kit's
#: engine object behind it.
KEPT = {"Aggregate": (3,)}


def _normalise_first(name: str, first: Any) -> Any:
    """Convert a leading histogram model, empty braces or single-column list for ``name``."""
    if name in MODELLED and isinstance(first, Histogram):
        return of_histogram(first)
    if is_braces(first) and (model := of_braces(name)) is not None:
        return model  # ``Histo2D({}, "x", "y")``: ROOT's model of no bins given
    if name in ONE_COLUMN and isinstance(first, list) and len(first) == 1:
        return first[0]  # ``Sum<double>({"x"})``: the braces make the string itself
    return first


def _given(name: str, arguments: tuple[Any, ...]) -> list[Any]:
    """A method's arguments as xrdroot takes them - a histogram that is its model as the
    model ROOT makes of one, which is its name, title and bins (see :mod:`.histmodels`)."""
    kept = KEPT.get(name, ())
    given = [each if at in kept else _unwrapped(each) for at, each in enumerate(arguments)]
    if given:
        given[0] = _normalise_first(name, given[0])
    return given


def _bound_extra(arguments: tuple[Any, ...], extra: Any) -> tuple[Any, ...]:
    """``Define("xy", f, extra_args={"y": 0.5})``: ``f`` given ``y`` itself, reading only
    the columns its other parameters name."""
    if not extra:
        return arguments
    at = next(i for i, each in enumerate(arguments) if callable(each))
    function, given = arguments[at], dict(extra)

    @functools.wraps(function)
    def bound(*values: Any) -> Any:
        return function(*values, **given)

    names = [name for name in inspect.signature(function).parameters if name not in given]
    rest = arguments[at + 1 :] or (names,)
    return (*arguments[:at], bound, *rest)


def _with_entry_list(frame: Any, arguments: tuple[Any, ...]) -> Any:
    """Filter ``frame`` to ``arguments[0].GetEntryList()`` when a single tree carries one."""
    if len(arguments) != 1:
        return frame
    from .treesource import entry_list_indices

    selected = entry_list_indices(arguments[0])
    if selected is None:
        return frame
    return frame.Filter(lambda entries: np.isin(entries, selected), ["rdfentry_"])


def _programs_own(source: Any) -> bool:
    """Whether ``source`` is a data source a program declared itself, and not one of the kit's.

    A macro's ``struct S : ROOT::RDF::RDataSource`` is translated into a class of the macro's
    own, while ``RDF.FromCSV``'s, ``FromSqlite``'s and ``RTrivialDS`` are classes of this
    package that bring a table of columns with them.
    """
    if not isinstance(source, RDataSource):
        return False
    return not type(source).__module__.startswith("xrdroot.")


def _with_size_columns(given: list[Any]) -> list[Any]:
    """``(name, files)`` as the source a frame reads, with ROOT's counting columns if it is an
    RNTuple: ``RNTupleDS`` offers ``R_rdf_sizeof_var`` for every collection and ``#var`` for
    it to be asked for by, and a frame of a ``TTree`` has neither."""
    from ...rdf.sources import holds_ntuple

    if not holds_ntuple(str(given[0]), given[1]):
        return given
    from .ntuplesource import rntuple_source

    return [rntuple_source(given[0], given[1])]


def _program_source(source: Any) -> Any:
    """A frame's source for a ``ROOT::RDF::RDataSource`` a macro declared itself, which ROOT's
    loop drives through the protocol of that source's own (see :mod:`.programsource`)."""
    from .programsource import ProgramSource

    return ProgramSource(source, max(1, int(_rdf.GetThreadPoolSize())))


def _existing_frame(arguments: tuple[Any, ...], options: dict[str, Any]) -> Any:
    """Return the inner frame directly when wrapping an ``RDataFrame`` or ``RDatasetSpec``."""
    if len(arguments) == 1 and isinstance(arguments[0], RDataFrame):  # RNode(node): itself
        return arguments[0]._inner
    from .experimental import RDatasetSpec

    if arguments and isinstance(arguments[0], RDatasetSpec):
        return arguments[0].frame(**options)
    return None


def _init_arguments(arguments: tuple[Any, ...]) -> list[Any]:
    """Resolve special single-argument sources or unwrap positional frame arguments."""
    if len(arguments) == 1:
        from .treesource import source_of

        special = source_of(arguments[0])
        if special is not None:
            return [special]
        if _programs_own(arguments[0]):
            return [_program_source(arguments[0])]
    return [_unwrapped(each) for each in arguments[:3]]


def _prepare_named(given: list[Any]) -> tuple[list[Any], str | None]:
    """Expand file lists, check missing local files and wrap RNTuple size columns."""
    given[1] = _as_files(given[1])
    missing = _not_there(given[1])
    if missing is not None and not isinstance(given[1], list):
        raise _unopened(missing)
    return _with_size_columns(given), missing


def _build_inner(given: list[Any], named: bool, options: dict[str, Any]) -> Any:
    """Construct the engine frame, translating missing-dataset errors into ROOT's message."""
    try:
        return _rdf.RDataFrame(*given, **options)
    except (KeyError, AttributeError) as why:  # the file holds no tree of that name
        if not named:
            raise
        raise _no_dataset(given[0], given[1], why) from None


def _snapshot_options(inner: Any, options: Any, keywords: dict[str, Any]) -> dict[str, Any]:
    """Resolve ``RSnapshotOptions`` and keyword arguments for ``Snapshot``."""
    from .snapshot import (
        ESnapshotOutputFormat,
        keywords_of,
        rvec_branch,
        storage_options,
        warn_of_default_format,
        warn_of_unused,
    )

    if isinstance(options, (tuple, list)):
        options = RSnapshotOptions(*options)
    given = {**keywords_of(options), **keywords}
    if options is not None:
        storage_options(options, given)
        warn_of_unused(options, bool(given.get("rntuple")))
    warn_of_default_format(
        inner,
        int(options.fOutputFormat) if options is not None
        else ESnapshotOutputFormat.kDefault,
    )
    if options is None or options.fVector2RVec:
        given["vector_factory"] = rvec_branch
    return given


def _default_snapshot_columns(inner: Any, rntuple: bool) -> tuple[Any, list[str]]:
    """Default column list for ``Snapshot``, including friends and omitting internal columns."""
    from .snapshot import IsInternalColumn

    inner, columns = _snapshot_with_friends(inner)
    # ROOT's own columns are no tree's: ROOT writes none of them unless one is asked
    # for by name (see ``IsInternalColumn``).
    columns = [name for name in columns if not IsInternalColumn(name)]
    if rntuple:
        selected = set(columns)
        columns = [
            name for name in columns
            if "." not in name or name.partition(".")[0] not in selected
            or inner._made(name)
        ]
    return inner, columns


def _snapshot_columns(inner: Any, column_spec: Any, given: dict[str, Any]) -> tuple[Any, Any]:
    """Normalise the column specification, dots, size branches and record fields."""
    from .snapshot import flat_braces, ntuple_record_fields, tree_fields

    columns = flat_braces(_unwrapped(column_spec))
    if isinstance(columns, tuple):
        columns = list(columns)
    columns = None if columns == "" else columns
    if given.get("rntuple"):
        columns = tree_fields(inner, columns, given)
    if columns is None:
        inner, columns = _default_snapshot_columns(inner, bool(given.get("rntuple")))
    if not isinstance(columns, str):  # a regular expression is one name pattern, not names
        columns = [str(name) for name in columns]
        inner, columns = _without_dots(inner, columns)
        columns = _counted_by(inner, columns)
    ntuple_record_fields(inner, columns, given)
    _refuse_unwritable(inner, columns)
    return inner, columns


class RDataFrame:
    """``ROOT.RDataFrame``, and every node a transformation of it makes."""

    #: The frame of xrdroot's this one is.
    _inner: Any

    @classmethod
    def __class_getitem__(cls, node: Any) -> Any:
        """``RInterface<RLoopManager>``: ROOT's frame is an instantiation of its interface, so a
        macro that names the template's instantiation gets the frame itself."""
        return cls

    def __new__(cls, *arguments: Any, **options: Any) -> Any:
        """A distributed ``RDataFrame`` when given an ``executor`` - a Dask client - as
        ROOT 6.36 on makes one; else a frame of this process's."""
        if options.get("executor") is not None:
            from .._distrdf import RDataFrame as distributed

            return distributed(*arguments, **options)
        return super().__new__(cls)

    def __init__(self, *arguments: Any, **options: Any) -> None:
        existing = _existing_frame(arguments, options)
        if existing is not None:
            self._inner = existing
            return
        given = _init_arguments(arguments)
        named = len(given) > 1 and isinstance(given[0], str)  # (treename, file or files)
        missing: str | None = None
        if named:
            given, missing = _prepare_named(given)
        inner = _build_inner(given, named, options)
        self._inner = _with_entry_list(inner, arguments)
        from .treesource import attach_description

        attach_description(self._inner._graph.source)
        if missing is not None:  # a chain's member is found missing when the loop reads it
            self._inner._graph.source.missing_file = missing

    def GetColumnType(self, name: str) -> str:
        """Split objects retain their class even when only the file describes it - and an
        alias is of the type of the column it names, as ROOT answers ``GetColumnType``."""
        kind = _type_name(self._inner, str(name))
        if kind.startswith("ROOT::RNTupleCardinality<"):
            from .readers import ntuple_column_type

            return ntuple_column_type(kind)
        return kind

    @classmethod
    def _of(cls, inner: Any) -> RDataFrame:
        made: RDataFrame = cls.__new__(cls)
        made._inner = inner
        return made

    def __repr__(self) -> str:
        return repr(self._inner)

    def GetColumnNames(self) -> Any:
        """Every column this frame can use, in ROOT's own order - a data source's size columns
        and single-leaf dotted aliases left out."""
        from .treeutils import ColumnNames_t

        raw = [
            name for name in (_listed(n) for n in self._inner.GetColumnNames()) if name is not None
        ]
        hidden = _single_leaf_aliases(self._inner, raw)
        return ColumnNames_t([name for name in raw if name not in hidden])

    def GetDefinedColumnNames(self) -> Any:
        """The columns a ``Define``, ``Redefine`` or ``Alias`` made, ``tdfDummy_`` left out."""
        from ..stl import std

        found = self._inner.GetDefinedColumnNames()
        return std.vector("string")([name for name in (str(each) for each in found)
                                     if name != DUMMY_COLUMN])

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        found = getattr(self._inner, name)
        if not callable(found):
            return found

        return (_Named if name in naming.CHECKS else _Method)(name, found)

    def GetDatasetTopLevelFieldNames(self) -> Any:
        """List the physical fields before definitions, aliases and member projections."""
        from ..stl import std

        source = self._inner._graph.source
        source = getattr(source, "main", source)
        table = _rdf._schema(getattr(source, "table", None))
        if hasattr(table, "records"):
            names = [branch.name for branch in table.records]
        elif hasattr(source, "readable"):
            # A data source's counting columns are no field of the file, and a dotted name is
            # a member of a record rather than a field at the top of it.
            names = [name for name in source.readable() if "." not in name]
        else:
            names = [name for name in source.names() if "." not in name]
        return std.vector["string"](sorted(names))

    def GetNFiles(self) -> int:
        return _file_count(self._inner._graph.source)

    @property
    def Book(self) -> Any:
        """``Book(helper)``, booked with ROOT's own default of no column list at all.

        A helper whose ``Exec`` takes only the slot is filled with every entry and needs no
        columns; one that needs them is refused in ROOT's words, so that a macro's
        ``EXPECT_THROW(Book(MaxSlotHelper(1u)), std::logic_error)`` hears it. A property, so
        that ``Book<R>(helper, columns)`` is still read as the method it is.
        """
        return _Booked("Book", self._inner.Book)

    def GetFilterNames(self) -> list[str]:
        """Every filter's name from the head of the graph down to here, and ROOT's own name
        for a filter a macro gave none.

        At the head - the frame a macro made before any ``Define`` - ROOT lists the filters
        of *every* branch of the graph, in the order they were made
        (``RLoopManager::GetFilterNames``); a node lists its own chain's
        (``RInterface::GetFilterNames``).
        """
        from ...rdf.graph import Filter, chain_of

        inner = self._inner
        nodes = (
            list(inner._graph.nodes) if inner._node is inner._graph.root
            else chain_of(inner._node)
        )  # fmt: skip
        return [str(node.name or UNNAMED_FILTER) for node in nodes if isinstance(node, Filter)]

    def Describe(self) -> RDFDescription:
        description: RDFDescription = _wrapped(self._inner.Describe())
        description._nfiles = self.GetNFiles()
        return description

    def Snapshot(
        self, treename: Any, filename: Any, columnNameRegexp: Any = "", options: Any = None,
        **keywords: Any,
    ) -> Any:
        """``Snapshot``: as xrdroot's, with ROOT's ``RSnapshotOptions`` as the fourth argument
        and its column list as a list, a tuple, a vector or a regular expression."""
        from .snapshot import watch_lazy

        given = _snapshot_options(self._inner, options, keywords)
        inner, columns = _snapshot_columns(self._inner, columnNameRegexp, given)
        bind_result("Snapshot", ())
        try:
            result = _Method("Snapshot", inner.Snapshot)(
                str(treename), str(filename), columns, **given
            )
        except OSError as why:  # a file the write could not make, as ROOT's TFile says it
            _unwritable(str(filename), why)
        watch_lazy(
            result, str(treename), str(filename), str(given.get("mode", "RECREATE")), given
        )
        return result

    def Aggregate(
        self, aggregator: Any, merger: Any, columnName: Any = "", initValue: Any = _NO_START,
        **keywords: Any,
    ) -> Any:
        """``Aggregate(aggregator, merger, column, init)``: given no initial value, ROOT starts
        every slot's accumulator at ``U()`` - the default value of the aggregator's own
        accumulator type, which is the type its first parameter is declared with. A
        translated macro's function keeps that type (see :func:`_accumulator_start`), so an
        aggregator that fills a ``TGraph`` begins at a ``TGraph`` and one of numbers at zero;
        a function written here instead, which carries no types, begins at zero as before."""
        if initValue is _NO_START:
            initValue = _accumulator_start(aggregator)
        return _Method("Aggregate", self._inner.Aggregate)(
            _accumulated(aggregator), merger, columnName, initValue, **keywords
        )

    def Vary(self, *arguments: Any, **keywords: Any) -> RDataFrame:
        """``Vary(column, expression, ...)``: other values for a column, one for each tag,
        which ``RDF.Experimental.VariationsFor`` books a result's variations from - by any
        of ROOT's overloads (see :mod:`.vary`)."""
        from .vary import vary

        given = tuple(_unwrapped(each) for each in arguments)
        return RDataFrame._of(vary(self._inner, given, keywords))

    def GetVariations(self) -> Any:
        """``GetVariations``: the variations of this frame's columns, described."""
        from .vary import described

        return described(self._inner)

    @property
    def Cache(self) -> _Method:
        """``Cache``: the columns read now and held in memory, a frame of its own over them.

        ROOT caches through a data source of its own, so the event loop runs when the cache
        is made - the definitions it read are not read again - and the cached frame's
        entries start again at nought. ``Cache<int>({"x"})`` names the type each of the
        cached columns has, which the columns of a cache have no other way to say: their
        values are what a frame reads, and a cache of ``int``s said ``double`` (see
        :func:`_cached_frame`).
        """
        return _Cached("Cache", functools.partial(_cached_frame, self))

    @property
    def HistoND(self) -> _Method:
        """``HistoND(model, columns, weight)``: a ``THnD`` of the columns, its model a
        ``THnD`` or what the constructor of one takes (see :mod:`.manyaxes`)."""
        from .manyaxes import book

        return _Method("HistoND", functools.partial(book, self._inner, "HistoND"))

    @property
    def HistoNSparseD(self) -> _Method:
        """``HistoNSparseD(model, columns, weight)``: a ``THnSparseD`` of the columns."""
        from .manyaxes import book

        return _Method("HistoNSparseD", functools.partial(book, self._inner, "HistoNSparseD"))

    @typed
    def Hist(self, kinds: Any, *arguments: Any) -> Any:
        """``Hist``: a ROOT 7 ``RHist`` of columns, booked (see :mod:`..histv7.frames`)."""
        from ..histv7.frames import book

        return book(self, arguments, kinds)

    def AsNumpy(self, columns: Any = None, exclude: Any = None, lazy: bool = False) -> Any:
        """Every column asked for, as a dict of NumPy arrays: read now, or - ``lazy`` - an
        ``AsNumpyResult`` that reads them when its value is asked for."""
        inner, names, left_out = self._inner, _unwrapped(columns), _unwrapped(exclude)
        bind_result("AsNumpy", ())  # its columns' ``Take``s
        made = AsNumpyResult(lambda: inner.AsNumpy(names, left_out), columns_of)
        return made if lazy else made.GetValue()


class SnapshotFrame(RDataFrame):
    """An eager snapshot can be used directly or accessed through its ready result."""

    def GetValue(self) -> RDataFrame:
        return self

    GetPtr = GetValue

    def IsReady(self) -> bool:
        return True


def _counted_by(inner: Any, columns: list[str]) -> list[str]:
    """ROOT's ``AddSizeBranches``: the count of a variable-size C array is written too.

    A branch declared ``vec[sz]/F`` cannot be written without the leaf counting its rows, so
    ``Snapshot`` writes ``sz`` just before ``vec`` even when only ``vec`` was asked for - the
    reopened frame then has both columns, as ROOT's does.
    """
    from ...rdf.graph import SourceColumn, plain

    tree = _rdf._schema(getattr(inner._graph.source, "table", None))
    if not isinstance(tree, TTree):
        return columns
    try:
        inputs = inner._columns_of(columns, "Snapshot")
    except Exception:  # a name this frame has no column for: the booking says so in ROOT's words
        return columns
    written = list(columns)
    for index in reversed(range(len(columns))):
        source = plain(inputs[index])
        if not isinstance(source, SourceColumn):
            continue
        branch = tree.branches.get(tree.qualified.get(source.name, source.name))
        record = getattr(branch, "record", None)
        if record is None or record.element is not None or len(record.leaves) != 1:
            continue  # not a plain branch of one leaf, so not a variable-size C array
        count = record.leaves[0].count
        if count is None or count.name in written:
            continue
        written.insert(index, count.name)
    return written


def _without_dots(inner: Any, columns: list[str]) -> tuple[Any, list[str]]:
    """ROOT's ``ReplaceDotWithUnderscore``: ``v.a`` is written as the branch ``v_a``.

    A dot means a leaf of a split branch, which is no name a tree holds a branch of, so
    ``Snapshot`` writes it with an underscore, says so in ROOT's own ``Info`` line, and does
    it through an alias - the column read is still ``v.a``, the one written ``v_a``. A name
    that would then be one the caller already asked for is refused in ROOT's words.
    """
    from ..core.messages import message

    written = list(columns)
    for index, name in enumerate(columns):
        text = str(name)
        dot = text.find(".")
        if dot <= 0 or dot == len(text) - 1:
            continue
        renamed = text.replace(".", "_")
        if renamed in columns:
            raise RuntimeError(
                f"Column {text} would be written as {renamed} but this column already "
                f"exists. Please use Alias to select a new name for {text}"
            )
        message("Info", "Snapshot", "Column %s will be saved as %s", text, renamed)
        inner = inner.Define(renamed, _identity, [text])
        written[index] = renamed
    return inner, written


def _identity(values: Any) -> Any:
    """Pass a column's batch through unchanged under a dot-free snapshot name."""
    return values


def _missing_entry(action: Any, why: LookupError) -> LookupError:
    """Format a missing-entry lookup error in ROOT's ``RDataFrame: Action (...)`` wording."""
    found = re.match(r"entry (\d+) has no value of the column '([^']+)'", str(why))
    if found is None:
        return why
    label = type(action).__name__ if action is not None else "Action"
    entry, column = found.group(1), found.group(2)
    return LookupError(
        f"RDataFrame: Action ({label}) could not retrieve value for column '{column}' for entry "
        f"{entry}. You can use the DefaultValueFor operation to provide a default value, or "
        "FilterAvailable/FilterMissing to discard/keep entries with missing values instead."
    )


def _missing_op(inner: Any, op: str, sized: tuple[Any, ...]) -> Any:
    """Handle ``FilterAvailable``, ``FilterMissing`` and ``DefaultValueFor`` for defined or
    absent columns on data-backed frames, matching ROOT 6.40."""
    if not sized:
        return None
    col = str(sized[0])
    defined = col in inner.GetDefinedColumnNames()
    present = col in inner._columns
    if not defined and present:
        return None
    if op == "DefaultValueFor":
        return _default_missing(inner, col, defined, sized)
    keep_all = defined if op == "FilterAvailable" else not present
    return RDataFrame._of(inner if keep_all else inner.Filter("false"))


def _default_missing(inner: Any, col: str, defined: bool, sized: tuple[Any, ...]) -> Any:
    if defined:
        return RDataFrame._of(inner)
    if len(sized) < 2:
        return None
    return RDataFrame._of(inner.Define(col, _constant(sized[1]), ["rdfentry_"]))


def _constant(value: Any) -> Any:
    """Batch callable returning ``value`` for every entry."""

    def fill(entries: Any) -> Any:
        return np.full(len(entries), value)

    fill._rdf_compiled = True  # type: ignore[attr-defined]
    return fill


def _keyword_define(inner: Any, sized: tuple[Any, ...]) -> tuple[Any, ...]:
    """Allow a C++ keyword column name such as ``Define('int', '1')`` as ROOT does."""
    from ...rdf import frame as _rdf_frame
    from ...rdf.expression import Scope
    from ...rdf.values import Value

    name = str(sized[0])
    keywords: Any = getattr(_rdf_frame, "CPP_KEYWORDS", ())
    if name not in keywords:
        return sized
    compute, inputs = inner._compute(sized[1], None, f"Define({name!r})")
    col_names = list(inputs)
    requested = [*col_names, "rdfentry_"]

    def evaluate(*columns: Any) -> Any:
        entries = columns[-1]
        data = {k: Value(v) for k, v in zip(col_names, columns[:-1], strict=True)}
        out = compute.evaluate(Scope(data.__getitem__, len(entries), entries)).data
        if isinstance(out, np.ndarray) and out.ndim == 0:
            return np.full(len(entries), out.item(), dtype=out.dtype)
        return out

    evaluate._rdf_compiled = True  # type: ignore[attr-defined]
    return (sized[0], evaluate, requested, *sized[2:])


def _single_leaf_aliases(inner: Any, names: list[str]) -> set[str]:
    """Dotted aliases for a single-leaf branch (``s.a`` for ``s``) that ROOT omits from names."""
    from ...rdf import _schema

    source = getattr(getattr(inner, "_graph", None), "source", None)
    schema = _schema(getattr(source, "table", None))
    qualified = getattr(schema, "qualified", None)
    branches = getattr(schema, "branches", None)
    if not qualified or not branches:
        return set()
    present = set(names)
    return {
        alias
        for alias, target in qualified.items()
        if target in present
        and alias.partition(".")[0] == target
        and not isinstance(branches.get(target), Group)
        and not inner._made(alias)
    }


def _friend_tables(inner: Any) -> list[tuple[str, Any]]:
    """Friend ``(alias, tree)`` pairs on ``inner``'s backing tree, or empty if none."""
    source = getattr(getattr(inner, "_graph", None), "source", None)
    table = getattr(source, "table", None)
    friends = getattr(table, "friends", None)
    return list(friends.items()) if isinstance(friends, dict) and friends else []


def _snapshot_with_friends(inner: Any) -> tuple[Any, list[str]]:
    """Include friend-tree columns in default ``Snapshot``, renaming collisions ``alias_col``."""
    cols = list(inner._names(None, None, "Snapshot"))
    friends = _friend_tables(inner)
    seen = set(cols)
    for alias, tree in friends:
        for col in tree.readable():
            if col not in seen:
                cols.append(col)
                seen.add(col)
            else:
                clean = f"{alias}_{col}".replace(".", "_")
                inner = inner.Define(clean, f"{alias}.{col}")
                cols.append(clean)
                seen.add(clean)
    return inner, cols


def _cached_frame(
    frame: Any, columns: Any = None, exclude: Any = None, declared: str | None = None
) -> Any:
    """``Cache``: a frame over the columns of ``frame``, read once and kept in memory.

    ROOT books a ``Take`` of each column - which runs no loop by itself - and reads the
    caches through a data source of its own that asks the takes for their values the first
    time an entry is read: the loop runs then, not when the cache is made, and a loop run
    for any other result of the frame fills the cache in the same pass, as ROOT's does.
    """
    inner = frame._inner
    names = inner._names(_unwrapped(columns), _unwrapped(exclude), "Cache")
    # ``Cache<T>`` is the type every cached column has, and ROOT reads it off the template
    # argument alone: a column's own answer is what its values are, which a cache keeps but
    # does not name - an ``int`` column of a cache would say ``double``.
    types = {name: declared or frame.GetColumnType(name) for name in names}
    taken = {name: inner.Take(name) for name in names}
    made = _rdf.RDataFrame(_CacheSource(taken, types))
    #: A data source of columns already read holds no branch to write the columns back into.
    made._graph.whole = False
    return made


class _Cached(_Method):
    """``Cache``, whose template argument is the type the cached columns are held as."""

    def __call__(self, *arguments: Any, **options: Any) -> Any:
        return super().__call__(*arguments, declared=self.types[0] if self.types else None,
                                **options)


class _CacheSource(Columns):
    """``RCacheDS``: a cache's columns, made of the takes read for the first time.

    ROOT's cache is a data source of the results of a ``Take`` of each column, read when
    its first entry is - so a ``Define`` the cache holds runs then, once, and a loop run
    for another result of the same frame fills the cache in that very pass. Until then the
    source knows the names and types of its columns and nothing of their values, and the
    number of its entries is the first thing asked of them.
    """

    def __init__(self, taken: dict[str, Any], types: dict[str, str]) -> None:
        self._taken = taken
        super().__init__(_unfilled(types), types, "a cache of columns in memory", "LazyDS")

    def _read(self) -> Columns:
        """The takes' values, as the columns of a source of their own - once."""
        taken, self._taken = self._taken, {}
        held = {name: _object_column(result.GetValue()) for name, result in taken.items()}
        filled = Columns(held, self.types, "a cache of columns in memory", "LazyDS")
        self.columns, self.types, self.entries = filled.columns, filled.types, filled.entries
        return filled

    def __len__(self) -> int:
        if self._taken:
            self._read()
        return int(self.entries)

    def read(self, name: str, start: int, stop: Any) -> Any:
        if self._taken:
            self._read()
        return self.columns[name][start:stop]


def _unfilled(types: dict[str, str]) -> dict[str, Any]:
    """A column of no values, for a source that knows only its columns' names so far.

    Named apart from :func:`_unread`, which builds the refusal of a file that is not there:
    two helpers of one name meant the cache was filled with its columns' *types*."""
    return {name: np.zeros(0) for name in types}


def _object_column(values: Any) -> Any:
    """A column of objects kept as objects - an ``object`` array of them.

    NumPy reads an array of iterables - a ``TH1F`` is its bins - as a table of their
    numbers, so a cached column of them would lose its class; ``Take`` gives the values as
    a list, and the class each is says whether the column is one of objects at all.
    """
    if not isinstance(values, list) or not values:
        return values
    first = type(values[0])
    if not (getattr(first, "__rdf_object__", False) or hasattr(first, "_cxx_layout_")):
        return values
    held = np.empty(len(values), dtype=object)
    for at, value in enumerate(values):
        held[at] = value
    return held


def columns_of(found: dict[str, Any]) -> dict[str, Any]:
    """The columns ``AsNumpy`` read, as PyROOT hands them back: arrays knowing what they view."""
    return {name: column(_column(each)) for name, each in found.items()}


def _numpy_column(name: str, values: Any) -> Any:
    """A column ``FromNumpy`` takes: numbers, or objects that are all strings - anything else in
    an ``object`` array refused with ROOT's error, an empty one too, which says nothing."""
    found = np.asarray(values)
    if found.dtype == object and not (found.size and all(isinstance(v, str) for v in found)):
        raise RuntimeError(
            f"Failure in creating column '{name}' for RDataFrame: the input column type is "
            "'object', which is not supported. Make sure your column type is supported"
        )
    return found


_NUMPY_CXX = {
    "bool": "bool",
    "int8": "Char_t",
    "uint8": "UChar_t",
    "int16": "Short_t",
    "uint16": "UShort_t",
    "int32": "Int_t",
    "uint32": "UInt_t",
    "int64": "Long64_t",
    "uint64": "ULong64_t",
    "float32": "Float_t",
    "float64": "Double_t",
}


def _numpy_cxx_type(arr: np.ndarray[Any, Any]) -> str:
    """C++ type name for a column passed to ``RDF.FromNumpy``."""
    if arr.dtype.kind in "OUS":
        return "std::string"
    return _NUMPY_CXX.get(arr.dtype.name, "Double_t")


def _from_numpy(columns: dict[str, Any]) -> RDataFrame:
    """``RDF.FromNumpy``: a frame over caller-owned NumPy arrays, a column per key."""
    held = {str(name): _numpy_column(str(name), values) for name, values in columns.items()}
    types = {name: _numpy_cxx_type(arr) for name, arr in held.items()}
    return RDataFrame(Columns(held, types, "RVecDS"))


def _from_pandas(frames: Any) -> RDataFrame:
    """``RDF::FromPandas``: a frame per pandas ``DataFrame``, a column for each of its own."""
    single = not isinstance(frames, dict)
    given = {"t": frames} if single else {str(key): value for key, value in frames.items()}
    if single:
        columns = {str(name): given["t"][name].to_numpy() for name in given["t"].columns}
        return _from_numpy(columns)
    raise UnsupportedFeatureError(
        "RDF::FromPandas of several named pandas DataFrames is not supported: pass one "
        "DataFrame, or build a frame per sample with RDF.FromNumpy instead."
    )


def _trivial(size: int = UNBOUNDED, skipEvenEntries: bool = False) -> RDataFrame:
    """``RDF.MakeTrivialDataFrame``: ROOT's demonstration source, one column ``col0`` of each
    entry's number - the odd entries only, when the even ones are skipped."""
    return RDataFrame(RTrivialDS(size, skipEvenEntries))


def _from_csv(*arguments: Any, **options: Any) -> RDataFrame:
    """``RDF.FromCSV``: a frame over a CSV file's columns (see :mod:`.datasources`)."""
    return RDataFrame(csv_source(*arguments, **options))


def _from_sqlite(fileName: Any, query: Any) -> RDataFrame:
    """``RDF.FromSqlite``: a frame over an ``RSqliteDS`` of the rows the query gives.

    ROOT makes the source and lets the loop tell it how many slots it runs - which is where
    the warning its own ``SetNSlots`` writes is emitted - so the frame is built over the
    source and not over the columns alone.
    """
    source = RSqliteDS(fileName, query)
    source.SetNSlots(max(1, int(_rdf.GetThreadPoolSize())))
    return RDataFrame(source)


def _from_results(*pairs: Any) -> RDataFrame:
    """``RDF.MakeLazyDataFrame``: a frame over columns ``Take`` booked."""
    return RDataFrame(lazy_source(*pairs))


def _model(*parts: Any) -> Any:
    """``TH1DModel`` and its kin: the tuple xrdroot books from, in the constructor's order -
    or the histogram itself, for ``TH1DModel(h)``, whose bins and title are the model."""
    if len(parts) == 1 and hasattr(parts[0], "_xrd"):
        return parts[0]
    return tuple(list(part) if isinstance(part, np.ndarray) else part for part in parts)


#: The frames ROOT draws a progress bar for (see ``ROOT.RDF.Experimental.AddProgressBar``),
#: by the graph whose next loop draws it, with the moment it was asked for - as ROOT's
#: ``ProgressHelper`` keeps its ``fBeginTime``. A bar is drawn once, as ROOT draws one per run.
PROGRESS: WeakKeyDictionary[Any, float] = WeakKeyDictionary()

#: How wide a bar's filled part is, as ROOT's is where nobody watches: a quarter of its
#: fifty columns.
BAR = 12


def progress_bar(graph: Any) -> None:
    """Note that the loops of ``graph`` are drawn with a bar, as ROOT's are on ``std::cout``:
    the run's line - a full bar, how long it took, the entries and their rate - is printed
    when its first result is computed, in the shape of the lines ROOT's own bar prints as
    a loop goes."""
    PROGRESS[graph] = time.monotonic()


#: What a file name may name and a disk may not have: ROOT's own error says the file is not
#: there, and its ``TTreeReader`` says so again when the loop finds it missing.
NOT_THERE = "file %s does not exist"


def _local_names(files: Any) -> list[str]:
    """The local paths a frame's second argument names - not a URL's, which needs no disk, and
    not a chain spec's ``?#tree`` - as they were given."""
    made = files if isinstance(files, list) else [files]
    names = []
    for each in made:
        if isinstance(each, str):
            text = each
        else:  # a ``TFile`` names itself, as one given as a source does
            text = str(each.GetName()) if hasattr(each, "GetName") else str(each)
        if "://" in text or not text:
            continue
        names.append(_split_query(text.split("#")[0])[0])
    return names


#: What a file name ROOT reads as a pattern of several: ``TChain::Add`` expands a glob, so
#: ``dataframe_samplecallback``'s ``prefix*`` names the files it wrote and not a file called
#: ``prefix*``.
PATTERN = re.compile(r"[*?[]")


def _split_query(name: str) -> tuple[str, str]:
    """A name as the path of a file and the ``?``-options ROOT reads it with.

    ROOT's ``ExpandGlob`` looks for the ``.root`` a file name ends with and takes the query
    after it, so that a pattern may hold a ``?`` of its own; a name with no such ending takes
    the query after its last ``?``. ``dataframe_regression_filenamewildcardquery.root?myq=xyz``
    is therefore the pattern ``...wildcardquery.root``, and not two files of ``?``.
    """
    at = name.find(".root")
    query = name.find("?", at + len(".root")) if at >= 0 else name.rfind("?")
    return (name, "") if query < 0 else (name[:query], name[query:])


def _as_files(files: Any) -> Any:
    """A frame's files as the names it reads: a name whose ``?``-options a local path takes
    none of is the file itself.

    ROOT hands ``expanded + "?query"`` to ``TFile::Open``, which reads the query as options;
    a local path here names no options, so the file the query was appended to is what is
    read - and an empty list of files is the ``std::invalid_argument`` ROOT makes of one.
    """
    if isinstance(files, list):
        if not files:
            raise ValueError("RDataFrame: empty list of input files.")
        return [name for each in files for name in _read_names(each)]
    if not isinstance(files, (str, bytes)) and isinstance(files, Iterable):
        # a frame takes any iterable of names, as ROOT's does - a generator of them
        # as much as a list, as the ATLAS analyses hand over
        return _as_files(list(files))
    found = _read_names(files)
    return found[0] if len(found) == 1 else found


def _read_names(name: Any) -> list[Any]:
    """One name as the files it names: itself, or the files of the pattern before its query."""
    if not isinstance(name, str) or "://" in name:
        return [name]
    base, query = _split_query(name)
    if not query:
        return [name]
    found = sorted(each for each in glob.glob(base) if os.path.isfile(each))
    return found or [base]


def _there(name: str) -> bool:
    """Whether a name a frame was given names a file of the disk - a chain's pattern, which
    ROOT expands, naming the files it matches."""
    if not PATTERN.search(name):
        return os.path.exists(name)
    return bool(glob.glob(name))


def _not_there(files: Any) -> str | None:
    """The first of a frame's files that is not there, as it was named, or ``None``."""
    return next((name for name in _local_names(files) if not _there(name)), None)


def _unopened(name: str) -> Exception:
    """ROOT's refusals of a frame of a file that is not there: the ``TFile::TFile`` error and
    the ``std::runtime_error`` a frame that reads no tree of it is - a single file a frame
    names is opened when the frame is made, and a chain's members only as the loop gets to
    them. A pattern that matches nothing is no file that is missing but a glob ROOT refuses
    before it opens anything at all, in the ``std::invalid_argument`` its loop manager makes."""
    if PATTERN.search(name):
        return ValueError(f"RDataFrame: The glob expression '{name}' did not match any files.")
    message("Error", "TFile::TFile", NOT_THERE, os.path.abspath(name))
    return RuntimeError(f"RDataFrame: the file {name} does not exist.")


#: The suffixes of a C++ source: a class a source declares is one no rootcling dictionary
#: describes, since a dictionary is made of a header's classes - which is why ROOT has no
#: ``TClass`` for the struct inside a test body and refuses the three things it cannot do
#: with such a column.
SOURCES = (".cxx", ".cc", ".cpp", ".c++", ".C")

#: ROOT's two refusals of a column whose type the interpreter does not know, in
#: ``RInterface.hxx``'s ``Snapshot`` and ``RDFInterfaceUtils.cxx``'s argument check.
NO_RUNTIME_TYPE = (
    'No runtime type information is available for column "%s" with type name "%s". Thus, it '
    "cannot be written to disk with Snapshot. Make sure to generate and load ROOT "
    "dictionaries for the type of this column."
)
NO_JIT_TYPE = (
    'The type of custom column "%s" (%s) is not known to the interpreter, but a '
    "just-in-time-compiled %s call requires this column. Make sure to create and load ROOT "
    "dictionaries for this column's class."
)


def _undictionaried(inner: Any, name: str) -> str | None:
    """ROOT's spelling of the class of a ``Define``d column no dictionary describes, if any.

    ROOT compiles every ``Define``, so it knows the column's type as the compiler spells it
    and asks ``TClass::GetClass`` for a dictionary; a class the program's own source declared
    has none, which is a column no ``Snapshot`` can write and no jitted expression can take as
    a parameter. xrdroot's ``Define`` is Python, so the class is the one the function's body
    makes, and its symbol is that class's place in the translation - a class inside a function
    body is shown with the ``()`` of the call that made it.
    """
    from .entrywise import made_class

    compute = getattr(getattr(inner, "_columns", {}).get(name), "compute", None)
    if not callable(compute):
        return None
    cls = made_class(compute)
    if cls is None:  # a function that makes no class of its own declares no type of its own
        return None
    declared = getattr(cls, "_cxx_decl_", None)
    if not declared or not str(declared[0]).endswith(SOURCES):
        return None
    return str(cls.__qualname__).replace(".<locals>.", "()::").replace(".", "::")


def _refuse_unwritable(inner: Any, columns: Any) -> None:
    """Refuse a ``Snapshot`` of a column whose class no dictionary describes, in ROOT's words.

    ROOT asks the interpreter for each column's type information before it opens the output
    file - a tree can hold only the classes a dictionary lays out - and it names the column
    and the type as the compiler spelt it.
    """
    for name in columns if isinstance(columns, list) else ():
        symbol = _undictionaried(inner, name)
        if symbol is not None:
            raise RuntimeError(NO_RUNTIME_TYPE % (name, symbol))


def _no_dataset(name: str, files: Any, why: Exception) -> Exception:
    """ROOT's refusal of a frame of a name its first file holds no tree of.

    ``CreateLMFromFile`` looks for a ``TTree`` and then an ``RNTuple`` of the name, and
    refuses everything else in the ``std::invalid_argument`` its loop manager makes: a name
    the file holds *as something else* - a ``TNamed``, say - is an unsupported data format,
    and one it does not hold at all is a dataset it cannot find. The file is asked, rather
    than the reader's own failure, because what raised there is the reading of the object and
    not the question of whether there is one.
    """
    first = files[0] if isinstance(files, list) else files
    held = _holds(first, str(name))
    if held is None:  # a file this reader cannot list: the failure itself is the evidence
        held = not isinstance(why, KeyError)
    what = "unsupported data format for" if held else "cannot find"
    return ValueError(f'RDataFrame: {what} dataset "{name}" in file "{first}".')


def _holds(path: Any, name: str) -> bool | None:
    """Whether a file holds an object of a name at all, whatever its class, or ``None`` for a
    file this process cannot list - the name says nothing then and the caller falls back."""
    from ...file import open_root

    try:
        with open_root(str(path)) as root:
            return name in root
    except Exception:  # a file that will not open is no evidence either way
        return None


def _column_named(inner: Any, name: str) -> str:
    """The column a name stands for: an alias carries the name of the column it names, and
    the tree a branch's type is asked of knows it by that one."""
    found = getattr(inner, "_columns", {}).get(name)
    return str(getattr(found, "name", name))


def _unread(why: Exception, source: Any = None) -> Exception:
    """A file of a chain that is not there when the loop reads it: ROOT's ``TFile`` error and
    then, in ``TTreeReader``'s or ``TTreeProcessorMT``'s words, the ``std::runtime_error`` the
    loop throws - the status code of a reader that could not open its file is 5.

    The file is named as the frame was given it - ROOT's ``TTreeProcessorMT`` quotes the name
    the chain was told - where the source remembers it, and by its path otherwise."""
    if not isinstance(why, FileNotFoundError):
        return why
    name = str(getattr(source, "missing_file", None) or why.filename or why)
    message("Error", "TFile::TFile", NOT_THERE, os.path.abspath(name))
    if _rdf.IsImplicitMTEnabled():
        return RuntimeError(
            f'TTreeProcessorMT::Process: an error occurred while opening file "{name}"')
    message(
        "Warning", "TTreeReader::SetEntryBase()",
        "There was an issue opening the last file associated to the TChain being processed.",
    )  # fmt: skip
    return RuntimeError(
        "An error was encountered while processing the data. TTreeReader status code is: 5")


def _refused_shape(action: Any, why: Exception) -> Exception:
    """ROOT's ``std::runtime_error`` for a graph whose columns hold different numbers of
    elements in one entry - ``Graph<std::vector<double>, std::vector<double>>`` of columns of
    one and two - which ROOT throws when the loop reads the entry and a graph cannot hold."""
    from ...rdf.values import Mismatch

    if getattr(action, "kind", None) not in GRAPHS or not isinstance(why, Mismatch):
        return why
    return RuntimeError(
        f"RDataFrame::Graph: entry {why.row} holds {why.sizes[0]} values of one column and "
        f"{why.sizes[1]} of the other, and a graph's points are one per entry of each."
    )


def _drawn_bar(entries: int, elapsed: float) -> str:
    """The line ROOT's bar prints of a run of ``entries`` entries that took ``elapsed``
    seconds: the bar, the time, the entries and their rate, in ``ProgressHelper``'s own
    shape, with nothing left to wait for."""
    rate = entries / elapsed if elapsed > 0.0 else 0.0
    return (
        f"|{'=' * BAR}|   [Elapsed: {_pretty(int(elapsed))}  files: 1 / 1  "
        f"events: {entries} / {entries}  {rate:.2e} evt/s  remaining ca.: {_pretty(0)}]\n"
    )


def _pretty(seconds: int) -> str:
    """``RDFHelpers.cxx``'s ``prettyPrint``: minutes and zero-filled seconds as ``1:05m``,
    with hours before them as ``1:02:05h`` when there are any."""
    hours, rest = divmod(seconds, 3600)
    minutes, moments = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{moments:02d}h"
    return f"{minutes}:{moments:02d}m"


def _draw_progress(result: Any) -> None:
    """The end of a run ROOT has been asked to draw a bar for, on ``std::cout`` as ROOT's is -
    which a macro's ``std::cout.rdbuf(...)`` captures, as the ROOT tests' does."""
    graph = getattr(result, "_graph", None)
    if graph is None:
        return
    begun = PROGRESS.pop(graph, None)
    if begun is None:
        return
    from ...cppstd.streams import cout

    source = getattr(graph, "source", None)
    entries = len(source) if source is not None and hasattr(source, "__len__") else 0
    cout << _drawn_bar(entries, time.monotonic() - begun)


def _warn_ready(results: list[Any]) -> None:
    """Warn if any handle passed to ``RunGraphs`` already holds a computed result."""
    ready = sum(1 for each in results if isinstance(each, RResultPtr) and each.IsReady())
    if ready:
        message(
            "Warning", "RunGraphs",
            f"Got {len(results)} handles from which {ready} link to results which are "
            "already ready.",
        )  # fmt: skip


def _run_local_graphs(results: list[Any]) -> int:
    """Execute non-distributed result graphs and finalise booked custom results."""
    given = [_unwrapped(each) for each in results]
    count = int(_rdf.RunGraphs([part for each in given for part in _parts(each)]))
    for each in given:
        if hasattr(type(each), "booked"):
            each.GetValue()
    return count


def _run_graphs(results: Iterable[Any]) -> int:
    """``RunGraphs``: the results' loops run together - a booked ``RHist``'s are the columns it
    is filled from; distributed results' graphs each run on their cluster.

    A list of no handles, and results whose loops have run already, are warned about first,
    as ROOT warns: what is left is the work still to do."""
    results = list(results)
    if not results:
        message("Warning", "RunGraphs", "Got an empty list of handles, now quitting.")
        return 0
    _warn_ready(results)
    if "_distrdf" in type(results[0]).__module__:
        from .._distrdf import RunGraphs

        return RunGraphs(results)
    return _run_local_graphs(results)


def _parts(result: Any) -> list[Any]:
    """The frame's own results a result is: itself, or the columns a booked ``RHist`` takes."""
    if not hasattr(type(result), "booked"):
        return [result]
    return [_unwrapped(part) for part in result.booked()]


class _RDF:
    """``ROOT.RDF``: the functions and models that go with ``RDataFrame``."""

    RunGraphs = staticmethod(_run_graphs)
    FromNumpy = staticmethod(_from_numpy)
    FromPandas = staticmethod(_from_pandas)
    SaveGraph = staticmethod(save_graph)
    MakeNumpyDataFrame = staticmethod(_from_numpy)
    FromCSV = staticmethod(_from_csv)
    MakeCsvDataFrame = staticmethod(_from_csv)
    FromSqlite = staticmethod(_from_sqlite)
    FromRNTuple = staticmethod(lambda name, files: RDataFrame(name, files))
    MakeLazyDataFrame = staticmethod(_from_results)
    MakeTrivialDataFrame = staticmethod(_trivial)
    MakeSqliteDataFrame = staticmethod(_from_sqlite)
    RDisplay = RDisplay
    RDataSource = RDataSource
    RNTupleDS = RNTupleDS
    RLazyDS = RLazyDS
    RSqliteDS = RSqliteDS
    RCsvDS = RCsvDS
    RNTupleDS = RNTupleDS
    RTrivialDS = RTrivialDS
    RNTupleDS = RNTupleDS
    TH1DModel = staticmethod(_model)
    TH2DModel = staticmethod(_model)
    TH3DModel = staticmethod(_model)
    TProfile1DModel = staticmethod(_model)
    TProfile2DModel = staticmethod(_model)
    THnDModel = staticmethod(_model)
    THnSparseDModel = staticmethod(_model)
    RSnapshotOptions = RSnapshotOptions
    ESnapshotOutputFormat = ESnapshotOutputFormat
    Experimental = Experimental
    RNode = RDataFrame
    RResultPtr = RResultPtr
    Not = staticmethod(Not)
    PassAsVec = PassAsVec

    @staticmethod
    def AsRNode(frame: Any) -> Any:
        """``AsRNode(node)``: any node of a frame as an ``RNode`` - which every node here is."""
        return frame

    def __getattr__(self, name: str) -> Any:
        if name == "Distributed":
            from .. import _distrdf

            return _distrdf.distributed_module()
        if name == "RResultHandle":  # built on the result pointer, so found after it
            from .handles import RResultHandle

            return RResultHandle
        raise AttributeError(f"ROOT has RDF.{name}; xrdroot.pyroot does not yet")

    def __repr__(self) -> str:
        return "<namespace ROOT::RDF>"


#: ``ROOT.RDF``.
RDF = _RDF()


#: ``ROOT::RDataFrame`` is ``ROOT::RInterface<ROOT::Detail::RDF::RLoopManager>``: one class, two
#: names, and a macro that names the interface or the frame itself gets the same object.
RInterface = RDataFrame
