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
from functools import cmp_to_key
from typing import Any, ClassVar

import numpy as np

from ...cppstd.objects import DTYPES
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

#: No fallback was passed to ``at``, which then behaves as an index that can throw.
_NO_FALLBACK = object()


def _integral_quotient(found: Any, given: list[Any]) -> Any:
    """A true-divide result as C's integer quotient when every operand is integral."""
    if not all(np.asarray(each).dtype.kind in "iu" for each in given):
        return None
    dtypes = [np.asarray(each).dtype for each in given if np.ndim(each)]
    return np.trunc(found).astype(np.result_type(*dtypes))


def _ufunc_result(ufunc: Any, found: Any, given: list[Any], first: Any) -> Any:
    """The value a ufunc gives back: an ``RVec`` for an RVec's left side, C's quotient for ints."""
    if ufunc is np.true_divide:
        quotient = _integral_quotient(found, given)
        if quotient is not None:
            found = quotient
    return found if isinstance(first, np.ndarray) else _made(found)


class _RVec(np.lib.mixins.NDArrayOperatorsMixin, _Vector):  # type: ignore[misc]
    """An ``RVec`` of one element type: a vector that does NumPy's arithmetic."""

    __slots__ = ("_lent", "_small")

    def __init__(self, *arguments: Any) -> None:
        #: Whether the elements were read through a pointer this vector was handed.
        self._lent = False
        #: Whether the storage is still the vector's inline buffer, as ROOT's ``isSmall`` asks.
        self._small = True
        super().__init__(*arguments)

    def _construct(self, first: Any, *rest: Any) -> None:
        """``RVec(pointer, n)`` is the memory it points at, not a copy: writing an element
        writes the array, until the ``RVec`` grows past it and has memory of its own."""
        memory = first.data() if isinstance(first, _Vector) else first
        if not (isinstance(memory, np.ndarray) and _is_count(rest)):
            super()._construct(first, *rest)
            self._small = len(self._data) <= inline_capacity(self._data.dtype)
            return
        lent = np.asarray(memory).reshape(-1)[: rest[0]]
        self._data = lent if lent.dtype == self.dtype else lent.astype(self.dtype)
        self._size = len(self._data)
        self._lent = self._data.base is not None
        self._small = False

    def _room(self, size: int) -> None:
        """Grow the storage - and once past the inline buffer, it stops being small."""
        if self._small and int(size) > inline_capacity(self._data.dtype):
            self._small = False
        super()._room(size)

    def push_back(self, value: Any) -> None:
        """Append one element, leaving the inline buffer once there is no room for it."""
        if self._small and self._size + 1 > inline_capacity(self._data.dtype):
            self._small = False
        super().push_back(value)

    def assign(self, values: Any, *rest: Any) -> None:
        """Replace the elements, keeping ROOT's inline-vs-allocated storage state."""
        super().assign(values, *rest)
        if self._small and len(self._data) > inline_capacity(self._data.dtype):
            self._small = False

    def at(self, index: int, fallback: Any = _NO_FALLBACK) -> Any:
        """The element at ``index``, or ``fallback`` past the end, as ROOT's RVec overloads it."""
        if fallback is not _NO_FALLBACK and not (0 <= index < len(self)):
            return fallback
        return self[index]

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
        given = [_operand(each) for each in inputs]
        out = kwargs.get("out")
        if out is not None:
            kwargs["out"] = tuple(_operand(each) for each in out)
        found = getattr(ufunc, method)(*given, **kwargs)
        if out is not None:
            returns = tuple(each if each is not None else found[i] for i, each in enumerate(out))
            return returns[0] if len(returns) == 1 else returns
        return _ufunc_result(ufunc, found, given, inputs[0])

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
        return self._small

    def std_swap(self, other: _RVec) -> None:
        """``std::swap`` of two RVecs, whose move assignment leaves a regular side regular."""
        one_small, other_small = self._small, other._small
        self.swap(other)
        if one_small != other_small:
            self._small = False
            other._small = False

    def Owns(self) -> bool:
        """ROOT's ``Owns()``: whether the memory is this vector's, and not one it adopted.

        The buffer a pointer and a count were read through is the caller's - until the
        vector grows, when it allocates memory of its own and the borrowed one is let go.
        """
        return not self._lent

    def swap(self, other: Any) -> None:
        """Exchange this vector's contents with ``other``, as ``RVec::swap`` does.

        Two allocated vectors exchange their buffers; two small ones exchange elements. A
        small vector meeting an adopting one becomes adopting as well, and both allocated
        vectors keep their storage classes.
        """
        if self is other:
            return
        if (not self._small and not other._small) or (self._small and other._lent) or (
            other._small and self._lent
        ):
            data, size, lent = self._data, self._size, self._lent
            self._data, self._size, self._lent = other._data, other._size, other._lent
            other._data, other._size, other._lent = data, size, lent
            self._small = other._small = False
            return
        mine = np.array(self._data[: self._size], copy=True)
        theirs = np.array(other._data[: other._size], copy=True)
        if len(theirs) > inline_capacity(self.dtype):
            self._small = False
        if len(mine) > inline_capacity(other.dtype):
            other._small = False
        self._data = theirs.astype(self.dtype, copy=True).reshape(-1)
        self._size = len(theirs)
        other._data = mine.astype(other.dtype, copy=True).reshape(-1)
        other._size = len(mine)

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


def _object_capacity(kind: Any) -> int:
    """How many objects of ``kind`` an ``RVec`` keeps inline, from the class's own size."""
    from ..core.declared import find_class

    name = str(getattr(kind, "__cpp_name__", kind.__name__))
    size = getattr(find_class(name), "_cxx_size_", 1)
    return inline_capacity(np.dtype(f"V{max(1, int(size))}"))


class _RVecInlineStorageSize:
    """ROOT's ``ROOT::Internal::VecOps::RVecInlineStorageSize<T>::value``."""

    value: ClassVar[dict[str, int]] = {
        spelled: inline_capacity(kind) for spelled, kind in DTYPES.items()
    }


class _InternalVecOps:
    """``ROOT::Internal::VecOps``: ROOT's own storage queries for ``RVec``."""

    RVecInlineStorageSize = _RVecInlineStorageSize

    def __repr__(self) -> str:
        return "<namespace ROOT::Internal::VecOps>"


#: ``ROOT::Internal::VecOps``.
InternalVecOps = _InternalVecOps()


class _Elements(list[Any]):
    """The memory of an ``RVec`` of objects. ``data()`` points at it, and a pointer is shown
    as what it points at: the first of them."""

    def __repr__(self) -> str:
        return repr(self[0]) if self else "nullptr"


def _moved_objects(vector: _ObjectRVec) -> list[Any]:
    """The objects a small RVec moves: copies of its elements, or its own storage."""
    if not vector._small:
        return vector._items
    return _Elements(copy.deepcopy(item) for item in vector._items)


class _ObjectRVec(_ObjectVector):
    """An ``RVec`` of objects - strings, collections, a program's own class. Made from a
    pointer and a count it is that memory until it grows, as ROOT's adopts it."""

    __slots__ = ("_lent", "_small")

    def __init__(self, *arguments: Any) -> None:
        #: Whether the elements are another's memory, which must not grow with this one.
        self._lent = False
        #: Whether the elements are still the vector's inline buffer, as ROOT's ``isSmall`` asks.
        self._small = True
        super().__init__()
        self._items = _Elements()
        if arguments:
            self._construct(*arguments)

    def _construct(self, first: Any, *rest: Any) -> None:
        if isinstance(first, list) and _is_count(rest):
            self._lent = True
            self._small = False
            self._items = first if rest[0] == len(first) else _Elements(first[: rest[0]])
        else:
            super()._construct(first, *rest)

    def _note_size(self) -> None:
        """Leave the inline buffer once the vector holds more objects than fit in it."""
        if self._small and len(self._items) > _object_capacity(self.element):
            self._small = False

    def _own(self) -> None:
        """Before growing: each element moved out of the memory that was lent."""
        if self._lent:
            self._lent = False
            self._items = _Elements(copy.copy(item) for item in self._items)

    def assign(self, values: Iterable[Any]) -> None:
        self._lent = False
        self._items = _Elements(self._stored(value) for value in values)
        self._note_size()

    def push_back(self, value: Any) -> None:
        self._own()
        super().push_back(value)
        self._note_size()

    def emplace_back(self, *args: Any) -> None:
        self._own()
        super().emplace_back(*args)
        self._note_size()

    def insert(self, *where: Any) -> Any:
        self._own()
        inserted = super().insert(*where)
        self._note_size()
        return inserted

    def resize(self, size: int, value: Any = None) -> None:
        self._own()
        super().resize(size, value)
        self._note_size()

    def clear(self) -> None:
        """``RVec::clear``: an owned vector destroys its objects and stays grown; an adopted
        one gives the borrowed memory back and becomes inline again, as ROOT's does."""
        if self._lent:
            self._lent = False
            self._small = True
            self._items = _Elements()
        else:
            self._items.clear()

    def isSmall(self) -> bool:
        """ROOT's ``isSmall()``: whether the objects are still the vector's inline buffer."""
        return self._small

    def Owns(self) -> bool:
        """ROOT's ``Owns()``: whether the memory is this vector's, not one it adopted."""
        return not self._lent

    def swap(self, other: Any) -> None:
        """Exchange this vector's elements, lent and storage state with ``other``."""
        items, lent, small = self._items, self._lent, self._small
        self._items, self._lent, self._small = other._items, other._lent, other._small
        other._items, other._lent, other._small = items, lent, small

    def std_swap(self, other: Any) -> None:
        """``std::swap`` of two object RVecs: a small side moves its elements one by one."""
        if self is other:
            return
        one_small, other_small = self._small, other._small
        mine = _moved_objects(self)
        theirs = _moved_objects(other)
        self_lent, self_small = self._lent, self._small
        other_lent, other_small = other._lent, other._small
        self._items, self._lent, self._small = theirs, other_lent, other_small
        other._items, other._lent, other._small = mine, self_lent, self_small
        if one_small != other_small:
            self._small = other._small = False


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


def _operand(value: Any) -> Any:
    """The array an operation reads from a vector, or the value itself."""
    if isinstance(value, _RVec):
        return value._elements() if value.chars else value.data()
    if isinstance(value, _ObjectVector):
        data = value.data()
        content = np.empty(len(data), dtype=object)
        content[:] = list(data)
        return content
    if isinstance(value, _Vector):
        return value.data()
    return value


def _batch(value: Any) -> Any:
    """One entry's argument as the batched functions take it: a batch of one collection."""
    if isinstance(value, (_Vector, _ObjectVector, list, tuple, np.ndarray)):
        content = np.asarray(_operand(value))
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
    return (
        kind in (list, tuple, np.ndarray)
        or _Vector in kind.__mro__
        or _ObjectVector in kind.__mro__
    )


def _is_choice_int(value: Any) -> bool:
    """Whether ``value`` is one of the integer types ROOT's template accepts."""
    kind = type(value)
    return type(kind) is type and kind in _CHOICE_INTS


class _CombinationsEntry(_OneEntry):
    """A single collection can use the same integer table without a batch of one."""

    def __call__(self, *values: Any) -> Any:
        if len(values) == 2 and self._function is _COMBINATIONS_FUNCTION:
            first, second = values
            if _is_choice_int(first) and _is_choice_int(second):
                left = np.repeat(np.arange(int(first), dtype=np.uint64), int(second))
                right = np.tile(np.arange(int(second), dtype=np.uint64), int(first))
                return _made(left), _made(right)
            if _is_choice_int(second) and _collection(first):
                content = np.asarray(_operand(first))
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


def _stable_sort(values: Any, comparator: Any = _NO_FALLBACK) -> Any:
    """``VecOps.StableSort(v)``: stable-sorted copy of ``v`` as an ``RVec``."""
    return _arranged(values, comparator)


def _sort(values: Any, comparator: Any = _NO_FALLBACK) -> Any:
    """``VecOps.Sort(v)``: sorted copy of ``v``, with ROOT's optional comparator."""
    return _arranged(values, comparator)


def _arranged(values: Any, comparator: Any) -> Any:
    """A copy of ``values`` in the order ``comparator`` puts it, or ascending."""
    if isinstance(values, _ObjectRVec):
        return type(values)(_ordered(list(values.data()), comparator))
    content = np.asarray(_operand(values))
    if comparator is _NO_FALLBACK:
        return _made(np.sort(content, kind="mergesort"))
    return _made(np.asarray(_ordered(list(content), comparator), dtype=content.dtype))


def _ordered(items: list[Any], comparator: Any) -> list[Any]:
    """The elements of ``items`` in comparator order; stable for equal elements."""
    if comparator is _NO_FALLBACK:
        return sorted(items, key=_sort_key)
    return sorted(items, key=cmp_to_key(lambda a, b: _comparison(comparator, a, b)))


def _sort_key(value: Any) -> Any:
    """A natural key for values whose own ``<`` is elementwise (an ``RVec``)."""
    if isinstance(value, _RVec):
        return tuple(value._elements().tolist())
    if isinstance(value, _ObjectRVec):
        return tuple(value.data())
    return value


def _comparison(comparator: Any, first: Any, second: Any) -> int:
    """``-1``, ``0`` or ``1`` for a C++ predicate comparator."""
    if comparator(first, second):
        return -1
    return 1 if comparator(second, first) else 0


def _product(values: Any, init: Any = _NO_FALLBACK) -> Any:
    """``Product(v)`` or ROOT's ``Product(v, init)``."""
    if init is _NO_FALLBACK:
        return _unbatched(_batched.Product(_batch(values)))
    result = init
    for item in np.asarray(_operand(values)):
        result = result * item
    return result


def _mean(values: Any, zero: Any = _NO_FALLBACK) -> Any:
    """``Mean(v)`` in double, or ROOT's ``Mean(v, zero)`` in ``zero``'s type."""
    if zero is _NO_FALLBACK:
        return _unbatched(_batched.Mean(_batch(values)))
    content = np.asarray(_operand(values))
    if len(content) == 0:
        return zero
    total = zero
    for item in content:
        total = total + item
    return total / len(content)


def _take(values: Any, index: Any, default: Any = _NO_FALLBACK) -> Any:
    """``Take(v, index)`` and ROOT's three-argument form that pads with ``default``."""
    if default is _NO_FALLBACK:
        return _unbatched(_batched.Take(_batch(values), _batch(index)))
    if isinstance(index, (_Vector, _ObjectVector, list, tuple, np.ndarray)):
        content = np.asarray(_operand(values))
        positions = np.asarray(_operand(index)).reshape(-1)
        picked = [content[int(pos)] if 0 <= int(pos) < len(content)
                  else default for pos in positions]
        if content.dtype.kind == "O":
            return type(values)(picked)
        return _made(np.asarray(picked, dtype=content.dtype))
    return _unbatched(_batched.Take(_batch(values), index, default))


def _argsort(values: Any, comparator: Any = _NO_FALLBACK) -> Any:
    """``Argsort(v)``: positions in ascending order, or by a C++ comparator."""
    if comparator is _NO_FALLBACK:
        return _unbatched(_batched.Argsort(_batch(values)))
    content = np.asarray(_operand(values))
    order = sorted(range(len(content)),
                   key=cmp_to_key(lambda a, b: _comparison(comparator, content[a], content[b])))
    return _made(np.asarray(order, dtype=np.uint64))


def _stable_argsort(values: Any, comparator: Any = _NO_FALLBACK) -> Any:
    """``StableArgsort(v)``: positions in stable order, or by a comparator."""
    return _argsort(values, comparator)


def _numeric_dtype(kind: Any, default: str) -> np.dtype:
    """The NumPy dtype of a VecOps template argument, or ROOT's default."""
    return np.dtype(default if kind is None else DTYPES.get(str(kind), default))


def _ret_dtype(kinds: tuple[Any, ...]) -> np.dtype:
    """The return dtype of a range generator: its second template argument, else double."""
    return _numeric_dtype(kinds[1] if len(kinds) > 1 else None, "double")


def _cast_range(values: np.ndarray, dtype: np.dtype) -> Any:
    """Floor an integral range then cast, as ROOT's ``Linspace``/``Arange`` do."""
    if dtype.kind in "iu":
        values = np.floor(values)
    return _made(values.astype(dtype))


def _linspace(kinds: tuple[Any, ...], arguments: tuple[Any, ...]) -> Any:
    """ROOT's ``Linspace``: ``n`` values from ``start`` to ``end``, or an empty vector."""
    start, end = arguments[0], arguments[1]
    count = arguments[2] if len(arguments) > 2 else 128
    endpoint = arguments[3] if len(arguments) > 3 else True
    dtype = _ret_dtype(kinds)
    if count == 0 or count > 2**63 - 1:
        return _made(np.array([], dtype=dtype))
    if count == 1:
        return _cast_range(np.array([np.longdouble(start)]), dtype)
    step = (np.longdouble(end) - np.longdouble(start)) / np.longdouble(count - int(bool(endpoint)))
    values = np.longdouble(start) + np.arange(count, dtype=np.longdouble) * step
    values[0] = np.longdouble(start)
    return _cast_range(values, dtype)


def _logspace(kinds: tuple[Any, ...], arguments: tuple[Any, ...]) -> Any:
    """ROOT's ``Logspace``: ``base`` to the exponents ``Linspace`` would give."""
    start, end = arguments[0], arguments[1]
    count = arguments[2] if len(arguments) > 2 else 128
    endpoint = arguments[3] if len(arguments) > 3 else True
    base = arguments[4] if len(arguments) > 4 else 10.0
    dtype = _ret_dtype(kinds)
    if count == 0 or count > 2**63 - 1:
        return _made(np.array([], dtype=dtype))
    if count == 1:
        exponent = np.longdouble(start)
        return _cast_range(np.array([np.power(np.longdouble(base), exponent)]), dtype)
    step = (np.longdouble(end) - np.longdouble(start)) / np.longdouble(count - int(bool(endpoint)))
    exponents = np.longdouble(start) + np.arange(count, dtype=np.longdouble) * step
    return _cast_range(np.power(np.longdouble(base), exponents), dtype)


def _arange(kinds: tuple[Any, ...], arguments: tuple[Any, ...]) -> Any:
    """ROOT's ``Arange``: ``start``, ``start + step``, ... before ``end``."""
    start, end, step = arguments
    dtype = _ret_dtype(kinds)
    span = np.longdouble(end) - np.longdouble(start)
    count = int(np.ceil(span / np.longdouble(step))) if step else 0
    if count <= 0 or count > 2**63 - 1:
        return _made(np.array([], dtype=dtype))
    values = np.longdouble(start) + np.arange(count, dtype=np.longdouble) * np.longdouble(step)
    return _cast_range(values, dtype)


def _construct(kinds: tuple[Any, ...], arguments: tuple[Any, ...]) -> Any:
    """``Construct<T>(pts, etas, phis, masses)``: an ``RVec<T>`` built from columns."""
    import xrdroot.pyroot as root

    target: Any = root
    for part in filter(None, str(kinds[0]).split("::")):
        target = getattr(target, part)
    columns = [np.asarray(_operand(value)) for value in arguments]
    items = [target(*row) for row in zip(*columns, strict=True)]
    return RVec[kinds[0]](items)


def _invariant_masses_px_py_pz_m(*arguments: Any) -> Any:
    """``InvariantMasses_PxPyPzM``: pair mass from Cartesian momenta and masses."""
    arrays = [np.asarray(_operand(value)) for value in arguments]
    dtype = np.result_type(*(array.dtype for array in arrays))
    x1, y1, z1, m1, x2, y2, z2, m2 = [array.astype(dtype) for array in arrays]
    e1 = np.sqrt(x1 * x1 + y1 * y1 + z1 * z1 + m1 * m1)
    e2 = np.sqrt(x2 * x2 + y2 * y2 + z2 * z2 + m2 * m2)
    total = (e1 + e2) ** 2 - (x1 + x2) ** 2 - (y1 + y2) ** 2 - (z1 + z2) ** 2
    return _made(np.sqrt(np.maximum(total, 0)).astype(dtype))


class _TemplateCall:
    """A VecOps template function: called bare, or with ``[...]`` type arguments."""

    def __init__(self, function: Callable[[tuple[Any, ...], tuple[Any, ...]], Any],
                 name: str) -> None:
        self._function = function
        self._name = name

    def __call__(self, *arguments: Any) -> Any:
        return self._function((), arguments)

    def __getitem__(self, kinds: Any) -> Callable[..., Any]:
        given = kinds if isinstance(kinds, tuple) else (kinds,)

        def called(*arguments: Any) -> Any:
            return self._function(given, arguments)

        return called

    def __repr__(self) -> str:
        return f"<ROOT::VecOps::{self._name} template>"


def _unique(values: Any) -> Any:
    """``VecOps.Unique(v)``: unique sorted elements of ``v`` as an ``RVec``."""
    return _made(np.unique(np.asarray(values)))


def _from_rvec(values: Any) -> Any:
    """``VecOps.FromRVec(v)``: unwrap an ``RVec`` to its underlying NumPy array."""
    return values.data() if isinstance(values, _RVec) else np.asarray(values)


def _swap_values(first: Any, second: Any) -> None:
    """``ROOT::VecOps::swap(a, b)``: exchange two RVecs' contents in place."""
    first.swap(second)


class _VecOps:
    """``ROOT.VecOps``: ROOT's functions of one collection, and ``RVec`` itself."""

    RVec = RVec
    swap = staticmethod(_swap_values)
    Map = staticmethod(_map)
    Filter = staticmethod(_filter)
    AsRVec = staticmethod(_as_rvec)
    FromRVec = staticmethod(_from_rvec)
    StableSort = staticmethod(_stable_sort)
    Sort = staticmethod(_sort)
    Unique = staticmethod(_unique)
    Product = staticmethod(_product)
    Mean = staticmethod(_mean)
    Take = staticmethod(_take)
    Argsort = staticmethod(_argsort)
    StableArgsort = staticmethod(_stable_argsort)
    Combinations = _one(_COMBINATIONS_FUNCTION)
    Linspace = _TemplateCall(_linspace, "Linspace")
    Logspace = _TemplateCall(_logspace, "Logspace")
    Arange = _TemplateCall(_arange, "Arange")
    Construct = _TemplateCall(_construct, "Construct")
    InvariantMasses_PxPyPzM = staticmethod(_invariant_masses_px_py_pz_m)

    def __getattr__(self, name: str) -> Any:
        found = getattr(_batched, name, None)
        if found is None or name.startswith("_") or name not in _batched.__all__:
            raise AttributeError(f"ROOT has VecOps.{name}; xrdroot.pyroot does not yet")
        return _one(found)

    def __repr__(self) -> str:
        return "<namespace ROOT::VecOps>"


#: ``ROOT.VecOps``.
VecOps = _VecOps()
