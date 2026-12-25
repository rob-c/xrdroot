"""``ROOT.RVec`` and ``ROOT::VecOps``: one entry's collection, and what is done to it.

    >>> v = RVec['double']([1.0, 2.0, 3.0])
    >>> (v * 2)[v > 1]
    <ROOT::VecOps::RVec<double> [4.0, 6.0]>
    >>> VecOps.Sum(v), VecOps.Max(v)
    (6.0, 3.0)

An ``RVec`` is a ``std::vector`` - ``push_back``, ``size``, ``[]`` - that does
arithmetic element by element and is indexed by a mask, as ROOT's is. Here it
is kept in NumPy, so anything NumPy does to an array it does to one, and
what comes back is an ``RVec`` again. ``RVecB``, ``RVecC``, ``RVecD``,
``RVecF``, ``RVecI``, ``RVecL``, ``RVecLL``, ``RVecU``, ``RVecUL`` and
``RVecULL`` are ROOT's short names for the usual types, as ``RVec.hxx`` spells them.

``VecOps`` has ROOT's functions of one collection. They are
:mod:`xrdroot.rdf.vecops`'s - the functions a ``Define`` string calls, over
whole batches of entries - given a batch of one, so the numbers are the
same whichever way they were reached.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

from ...rdf import kernels
from ...rdf import vecops as _batched
from ...tree import Jagged
from ..stl import (
    _NUMERIC_ASSIGN_READERS,
    _ObjectVector,
    _Template,
    _Vector,
    cpp_name,
)
from ..vectorassign import register as _register_vector_assignment
from ..vectorvalue import register as _register_vector_value

__all__ = ["RVec", "RVecB", "RVecC", "RVecD", "RVecF", "RVecI", "RVecL", "RVecLL", "RVecU",
           "RVecUL", "RVecULL", "VecOps"]  # fmt: skip


class _RVec(np.lib.mixins.NDArrayOperatorsMixin, _Vector):  # type: ignore[misc]
    """An ``RVec`` of one element type: a vector that does NumPy's arithmetic."""

    __slots__ = ("_lent",)

    def __init__(self, *arguments: Any) -> None:
        #: Whether the elements were read through a pointer this vector was handed.
        self._lent = False
        super().__init__(*arguments)

    def _construct(self, first: Any, *rest: Any) -> None:
        """``RVec(pointer, n)`` is the memory it points at, not a copy: writing an element
        writes the array, until the ``RVec`` grows past it and has memory of its own."""
        memory = first.data() if isinstance(first, _Vector) else first
        if not (isinstance(memory, np.ndarray) and _is_count(rest)):
            super()._construct(first, *rest)
            return
        lent = memory.reshape(-1)[: rest[0]]
        self._data = lent if lent.dtype == self.dtype else lent.astype(self.dtype)
        self._size = len(self._data)
        self._lent = self._data.base is not None

    def __repr__(self) -> str:
        return f"<{self.__cpp_name__} {self._elements().tolist()!r}>"

    def __str__(self) -> str:
        """As ROOT's ``operator<<`` writes an ``RVec``: ``{ 1, 2, 0.666667 }``, each element as
        a C++ stream writes it - six digits - and a ``bool`` as ``1`` or ``0``."""
        kind = self.dtype.kind
        items = [f"{value:g}" if kind == "f" else str(int(value)) for value in self._elements()]
        return "{ " + ", ".join(items) + " }"

    def __array_ufunc__(self, ufunc: Any, method: str, *inputs: Any, **kwargs: Any) -> Any:
        """NumPy's arithmetic, an ``RVec`` again when one is its left side; an array, as
        PyROOT gives back ``array == rvec``, when an array is."""
        given = [each.data() if isinstance(each, _Vector) else each for each in inputs]
        found = getattr(ufunc, method)(*given, **kwargs)
        return found if isinstance(inputs[0], np.ndarray) else _made(found)

    def __getitem__(self, index: Any) -> Any:
        if type(index) is not int and isinstance(index, (list, np.ndarray, _Vector)):
            if isinstance(index, _RVec):
                if len(index) != len(self):
                    raise TypeError(
                        f"Cannot index RVecN of size {len(self)} with condition vector of "
                        f"different size ({len(index)}).")
                index = np.asarray(index, dtype=bool)
            else:
                index = np.asarray(index)
            return _made(self.data()[index])
        return _Vector.__getitem__(self, index)

    def isSmall(self) -> bool:
        """ROOT's ``isSmall()``: whether the elements are still the vector's inline buffer.

        An ``RVec`` keeps its first elements inside itself and allocates once it grows past
        them, and it stays grown: the memory it allocated is not given back until it is
        destroyed, so ``isSmall`` is false for good after the vector has grown - and false
        for a vector reading through memory it was handed, which is not its own buffer.
        """
        return self.Owns() and len(self._data) <= inline_capacity(self.dtype)

    def Owns(self) -> bool:
        """ROOT's ``Owns()``: whether the memory is this vector's, and not one it adopted.

        The buffer a pointer and a count were read through is the caller's - until the
        vector grows, when it allocates memory of its own and the borrowed one is let go.
        """
        return not (self._lent and self._data.base is not None)

    def __eq__(self, other: object) -> Any:
        return _made(np.equal(self._elements(), self._compared_with(other)))

    def __ne__(self, other: object) -> Any:
        return _made(np.not_equal(self._elements(), self._compared_with(other)))

    def _elements(self) -> Any:
        """The elements as NumPy sees them - an ``RVec`` of characters is numbers.

        ``data()`` answers the text of a ``char`` vector, because C++'s
        ``std::vector<char>::data()`` is a ``char *`` and PyROOT gives one back as a ``str``.
        An ``RVec`` is a vector of values to do arithmetic on - ROOT's own ``RVec<char>`` is
        compared elementwise with another like any other - so everything that reads the
        elements of one reads them here.
        """
        return self._data[: self._size]

    def _compared_with(self, other: object) -> Any:
        """Another ``RVec``'s elements, a string's characters as the numbers one holds, or
        the array a sequence is - what this vector is compared with, element by element."""
        if isinstance(other, _RVec):
            return other._elements()
        if isinstance(other, str):
            return np.frombuffer(other.encode("latin-1"), dtype=self._data.dtype)
        return np.asarray(other)

    #: An ``RVec``'s ``==`` answers the elementwise array NumPy makes of two, not a
    #: predicate a hash can agree with, so it stays what an unhashable value is.
    __hash__ = None  # type: ignore[assignment]


#: ``R__HARDWARE_INTERFERENCE_SIZE`` and ``sizeof(SmallVectorBase)``, which ROOT's inline
#: capacity of an ``RVec`` is worked out from: twelve ``int``s and eight ``double``s, as the
#: x86-64 oracle measures them.
INTERFERENCE = 64
SMALL_BASE = 16


def inline_capacity(kind: Any) -> int:
    """How many elements of ``kind`` an ``RVec`` keeps inline before it allocates.

    ROOT's ``RVecInlineStorageSize``: a cacheline less the small vector's base, but never
    fewer than eight elements - unless eight of them would be over a kibibyte, and then none.
    ``kind`` is a NumPy dtype, which is what an ``RVec``'s class carries: C++'s ``int`` is
    four bytes where NumPy's ``int`` is the platform's longest, so a C++ spelling is not taken.
    """
    itemsize = np.dtype(kind).itemsize
    per_line = (INTERFERENCE - SMALL_BASE) // itemsize
    if per_line >= 8:
        return int(per_line)
    return 0 if itemsize * 8 > 1024 else 8


def _is_count(rest: tuple[Any, ...]) -> bool:
    """Is what follows a constructor's first argument one number, the ``n`` after a pointer?"""
    return len(rest) == 1 and isinstance(rest[0], (int, np.integer))


class _Elements(list[Any]):
    """The memory of an ``RVec`` of objects. ``data()`` points at it, and a pointer is shown
    as what it points at: the first of them."""

    def __repr__(self) -> str:
        return repr(self[0]) if self else "nullptr"


class _ObjectRVec(_ObjectVector):
    """An ``RVec`` of objects - strings, collections, a program's own class. Made from a
    pointer and a count it is that memory until it grows, as ROOT's adopts it."""

    __slots__ = ("_lent",)

    def __init__(self, *arguments: Any) -> None:
        #: Whether the elements are another's memory, which must not grow with this one.
        self._lent = False
        super().__init__()
        self._items = _Elements()
        if arguments:
            self._construct(*arguments)

    def _construct(self, first: Any, *rest: Any) -> None:
        if isinstance(first, _Elements) and _is_count(rest):
            self._lent = True
            self._items = first if rest[0] == len(first) else _Elements(first[: rest[0]])
        else:
            super()._construct(first, *rest)

    def _own(self) -> None:
        """Before growing: each element moved out of the memory that was lent."""
        if self._lent:
            self._lent = False
            self._items = _Elements(copy.copy(item) for item in self._items)

    def assign(self, values: Iterable[Any]) -> None:
        self._lent = False
        self._items = _Elements(self._stored(value) for value in values)

    def push_back(self, value: Any) -> None:
        self._own()
        super().push_back(value)

    def emplace_back(self, *args: Any) -> None:
        self._own()
        super().emplace_back(*args)

    def insert(self, *where: Any) -> Any:
        self._own()
        return super().insert(*where)

    def resize(self, size: int, value: Any = None) -> None:
        self._own()
        super().resize(size, value)


def _rvec_class(kind: Any) -> type:
    """``RVec<kind>``: of numbers, a vector that does NumPy's arithmetic; of collections or
    strings - ``RVec<RVec<size_t>>`` - a vector of them, as ``std::vector`` holds them."""
    if not isinstance(kind, np.dtype):
        spelled = cpp_name(kind)
        named = {"element": kind, "value_type": spelled, "__slots__": (),
                 "__cpp_name__": f"ROOT::VecOps::RVec<{spelled}>"}  # fmt: skip
        return _register_vector_value(type(f"RVec<{spelled}>", (_ObjectRVec,), named), kind, False)
    name = f"ROOT::VecOps::RVec<{cpp_name(kind)}>"
    members = {"dtype": kind, "value_type": cpp_name(kind), "__cpp_name__": name}
    made = _register_vector_value(type(name, (_RVec,), {"__slots__": (), **members}),
                                  kind, True)
    return _register_vector_assignment(made, "rvec", _NUMERIC_ASSIGN_READERS)


#: ``ROOT.RVec``, and ``ROOT.VecOps.RVec``: ``RVec['float']`` is ``RVec<float>``.
RVec = _Template("RVec", 1, _rvec_class)
RVecB = RVec["bool"]
RVecD = RVec["double"]
RVecF = RVec["float"]
RVecI = RVec["int"]
RVecL = RVec["long"]
RVecB = RVec["bool"]
#: The rest of ROOT's ``RVec`` typedefs (``ROOT/RVec.hxx``), each the element type ROOT's is.
RVecC = RVec["char"]
RVecLL = RVec["long long"]
RVecU = RVec["unsigned int"]
RVecUL = RVec["unsigned long"]
RVecULL = RVec["unsigned long long"]


def _made(values: Any) -> Any:
    """What a NumPy result is given back as: an ``RVec`` for an array, else as it is."""
    if isinstance(values, np.ndarray) and values.ndim == 1:
        return RVec[values.dtype](values)
    if isinstance(values, np.generic):
        return values.item()
    return values


def _batch(value: Any) -> Any:
    """One entry's argument as the batched functions take it: a batch of one collection."""
    if isinstance(value, (_Vector, list, tuple, np.ndarray)):
        content = np.asarray(value.data() if isinstance(value, _Vector) else value)
        return Jagged(content, [0, len(content)])
    return value


def _unbatched(value: Any) -> Any:
    if isinstance(value, Jagged):
        return _made(np.asarray(value[0]))
    if isinstance(value, tuple):
        return tuple(_unbatched(each) for each in value)
    if isinstance(value, np.ndarray):
        return _made(value.reshape(-1)[0]) if value.size else _made(value)
    return _made(value)


class _OneEntry:
    """A batched function of :mod:`xrdroot.rdf.vecops` as a function of one entry's values -
    and, by ``[...]``, the same function, as C++'s ``InvariantMass<float>`` names it."""

    def __init__(self, function: Callable[..., Any]) -> None:
        self._function = function
        #: The function of whole batches, which a frame is given in place of this one.
        self.batched = function
        self.__name__ = function.__name__
        self.__doc__ = function.__doc__

    def __call__(self, *values: Any) -> Any:
        if len(values) == 1 and self._function in (_batched.Max, _batched.Min):
            # An empty row gives NaN. It contributes no candidate when reducing
            # a vector of extrema, which may also contain non-empty rows.
            row = np.asarray(values[0])
            if row.size:
                reduce = np.fmax if self._function is _batched.Max else np.fmin
                return _made(reduce.reduce(row))
        return _unbatched(self._function(*(_batch(value) for value in values)))

    def __getitem__(self, kinds: Any) -> _OneEntry:
        return self


#: These scalars convert without a user-defined integer coercion.
_CHOICE_INTS = (int, bool, np.int8, np.int16, np.int32, np.int64, np.longlong,
                np.uint8, np.uint16, np.uint32, np.uint64, np.ulonglong)

#: Replacing the batched callback must keep using the general evaluator.
_COMBINATIONS_FUNCTION = _batched.Combinations


def _collection(value: Any) -> bool:
    kind = type(value)
    if type(kind) is not type:
        return False
    return kind in (list, tuple, np.ndarray) or _Vector in kind.__mro__


class _CombinationsEntry(_OneEntry):
    """A single collection can use the same integer table without a batch of one."""

    def __call__(self, *values: Any) -> Any:
        if len(values) == 2 and self._function is _COMBINATIONS_FUNCTION:
            first, second = values
            if type(type(second)) is type and type(second) in _CHOICE_INTS and _collection(first):
                content = np.asarray(first.data() if isinstance(first, _Vector) else first)
                count, width = len(content), int(second)
                table = kernels._table(count, width)
                return tuple(_made(table[:, i]) for i in range(width))
        return super().__call__(*values)


def _one(function: Callable[..., Any]) -> _OneEntry:
    """A batched function as a function of one entry's values."""
    if function is _COMBINATIONS_FUNCTION:
        return _CombinationsEntry(function)
    return _OneEntry(function)


def _map(*arguments: Any) -> Any:
    """``Map(v, f)`` - and ``Map(v1, v2, f)`` - ``f`` of each element, in an ``RVec``."""
    *values, function = arguments
    return _made(np.asarray([function(*each) for each in zip(*values, strict=False)]))


def _filter(values: Any, function: Callable[[Any], Any]) -> Any:
    """``Filter(v, f)``: the elements ``f`` is true for."""
    return _made(np.asarray([each for each in values if function(each)], dtype=values.dtype))


#: The class of each ``RVec`` that adopted an array, by the class it adopts as.
_ADOPTING: dict[type, type] = {}


def _adopting(cls: type) -> type:
    """``cls`` that remembers what it adopted - ``__adopted__``, which keeps it alive - and is
    Python's to free, as ROOT marks an ``RVec`` made by ``AsRVec``."""
    if cls not in _ADOPTING:
        members = {
            "__slots__": ("_adopted",),
            "__python_owns__": True,
            "__adopted__": property(lambda self: self._data if self._adopted is None
                                    else self._adopted),
        }
        _ADOPTING[cls] = type(cls.__name__, (cls,), members)
    return _ADOPTING[cls]


def _as_strings(values: Any) -> Any:
    """An array of strings - or of objects, all of one type - as an ``RVec`` of copies."""
    items = values.reshape(-1).tolist()
    if len({type(item) for item in items}) > 1:
        raise TypeError(
            "All elements in the numpy array must be of the same type for AsRVec to make "
            f"one RVec of them, and these are {sorted({type(i).__name__ for i in items})}"
        )
    kind = "std::string" if not items or isinstance(items[0], str) else type(items[0])
    return RVec[kind](items)


def _as_rvec(given: Any) -> Any:
    """``VecOps.AsRVec(array)``: an ``RVec`` over the array's own memory, flattened - writing
    an element writes the array - or over another ``RVec``'s; strings are copied."""
    values = given.data() if isinstance(given, _RVec) else np.asarray(given)
    if values.dtype.kind in "OUS":
        return _as_strings(values)
    flat = values if values.ndim == 1 else values.reshape(-1)
    made = _adopting(RVec[values.dtype])()
    made._data, made._size = flat, flat.size
    made._adopted = None if flat is given else given
    return made


def _stable_sort(values: Any) -> Any:
    """``VecOps.StableSort(v)``: stable-sorted copy of ``v`` as an ``RVec``."""
    arr = np.asarray(values)
    return _made(np.sort(arr, kind="mergesort"))


def _unique(values: Any) -> Any:
    """``VecOps.Unique(v)``: unique sorted elements of ``v`` as an ``RVec``."""
    return _made(np.unique(np.asarray(values)))


def _from_rvec(values: Any) -> Any:
    """``VecOps.FromRVec(v)``: unwrap an ``RVec`` to its underlying NumPy array."""
    return values.data() if isinstance(values, _RVec) else np.asarray(values)


class _VecOps:
    """``ROOT.VecOps``: ROOT's functions of one collection, and ``RVec`` itself."""

    RVec = RVec
    Map = staticmethod(_map)
    Filter = staticmethod(_filter)
    AsRVec = staticmethod(_as_rvec)
    FromRVec = staticmethod(_from_rvec)
    StableSort = staticmethod(_stable_sort)
    Unique = staticmethod(_unique)

    def __getattr__(self, name: str) -> Any:
        found = getattr(_batched, name, None)
        if found is None or name.startswith("_") or name not in _batched.__all__:
            raise AttributeError(f"ROOT has VecOps.{name}; xrdroot.pyroot does not yet")
        return _one(found)

    def __repr__(self) -> str:
        return "<namespace ROOT::VecOps>"


#: ``ROOT.VecOps``.
VecOps = _VecOps()
