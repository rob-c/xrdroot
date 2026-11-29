"""Objects, arrays and overloads: the C++ a translation leans on that is not arithmetic.

Arrays of numbers are NumPy arrays of the declared width (``double`` is
``float64``, ``float`` is ``float32``, ``int`` is ``int32``), so ``&a[3]`` is
the view ``a[3:]`` and a ROOT function writing into it writes into ``a``.
Arrays of anything else are lists. :class:`Overloaded` is C++ overloading:
one Python name that picks, by the number and then the types of its
arguments, which of several translated functions to call.
"""

from __future__ import annotations

import bisect
import functools
import itertools
import operator
from collections.abc import Callable, Iterable, Iterator
from typing import Any

import numpy as np

from .buffers import CharBuffer
from .valuecopy import value_copy as value_copy

__all__ = [
    "AN_OBJECT",
    "array",
    "convertible",
    "function_template",
    "UNGIVEN",
    "Overloaded",
    "value_copy",
    "dynamic_cast",
    "set_item",
    "set_attr",
    "Pair",
    "iterate",
    "sort_range",
    "sorted_range",
    "reverse_range",
    "replace_range",
    "generate_range",
    "iota_range",
    "count_range",
    "for_each_range",
    "count_if_range",
    "rotate_range",
    "nth_element_range",
    "partial_sort_range",
    "inner_product_range",
    "find_range",
    "unique_range",
    "remove_range",
    "every_range",
    "fill_range",
    "clamp",
    "lower_bound_range",
    "binary_search_range",
    "extreme_range",
    "accumulate_op",
    "upper_bound_place",
    "lower_bound_place",
    "equal_bounds",
    "merged_range",
    "set_range",
    "includes_range",
    "partition_range",
    "is_partitioned_range",
    "partition_point_range",
    "make_heap_range",
    "push_heap_range",
    "pop_heap_range",
    "sort_heap_range",
    "is_heap_range",
    "is_heap_until_range",
    "minmax_element_range",
    "minmax_value",
    "minmax_range",
    "lexicographical_range",
    "equal_values",
    "mismatch_range",
    "find_first_of_range",
    "search_range",
    "find_end_range",
    "adjacent_find_range",
    "unique_copy_range",
    "copy_if_range",
    "remove_if_range",
    "replace_if_range",
    "move_range",
    "swap_ranges_range",
    "transform_binary_range",
    "partial_sum_range",
    "adjacent_difference_range",
    "reduce_range",
    "transform_reduce_range",
    "exclusive_scan_range",
    "inclusive_scan_range",
    "greatest_common_divisor",
    "least_common_multiple",
    "midpoint",
    "CppException",
    "throw",
    "pointee",
    "preinc",
    "postinc",
    "INTEGRAL",
    "REAL",
]

class _Ungiven:
    """The default of a parameter whose C++ default is worked out at each call."""

    def __repr__(self) -> str:
        return "UNGIVEN"


#: What a parameter holds when the call gave it nothing and its default is yet to be made.
UNGIVEN = _Ungiven()

#: The character types, whose arrays are :class:`~.buffers.CharBuffer` s.
CHARACTERS = frozenset({"char", "signed char", "unsigned char"})

#: The NumPy type an array of each C++ arithmetic type is made of.
DTYPES = {
    "bool": np.bool_,
    "char": np.int8,
    "signed char": np.int8,
    "unsigned char": np.uint8,
    "short": np.int16,
    "unsigned short": np.uint16,
    "int": np.int32,
    "unsigned int": np.uint32,
    "long": np.int64,
    "unsigned long": np.uint64,
    "long long": np.int64,
    "unsigned long long": np.uint64,
    "float": np.float32,
    "double": np.float64,
    "long double": np.float64,
}


def _filled(shape: tuple[int, ...], make: Callable[[], Any]) -> list[Any]:
    """Rows of elements, every level one C++ destroys as its scope ends - ``A a[2][3]``."""
    if len(shape) == 1:
        return ObjectArray(make() for _ in range(shape[0]))
    return ObjectArray(_filled(shape[1:], make) for _ in range(shape[0]))


def _flat(items: Any) -> list[Any]:
    """The values of a nested initialiser, one level per element - an array's included, as
    ``double b[2] = a``-like copies hand one over."""
    if isinstance(items, (list, tuple, np.ndarray)):
        return [value for item in items for value in _flat(item)]
    return [items]


def array(ctype: str, shape: Any, init: Any = None, make: Callable[..., Any] | None = None) -> Any:
    """A C array of ``ctype`` - zeros, or ``init`` padded with zeros as C pads it.

    ``shape`` is a length or a tuple of them; ``make`` builds each element of
    an array of objects, which is a (nested) list.
    """
    dims = tuple(int(n) for n in shape) if isinstance(shape, (tuple, list)) else (int(shape),)
    dtype = DTYPES.get(ctype)
    if dtype is None:
        return _object_array(dims, init, make)
    out = np.zeros(dims, dtype=dtype)
    if ctype in CHARACTERS:  # memory a char* writes C strings into: :mod:`.buffers`
        out = out.view(CharBuffer)
    if init is not None:
        _fill(out, init)
    return out


def _fill(out: Any, init: Any) -> None:
    if out.ndim == 1:
        values = _flat(init)[: out.shape[0]]
        out[: len(values)] = values
        return
    for row, values in zip(out, init, strict=False):
        _fill(row, values)


class ObjectArray(list[Any]):
    """A C array of objects: ``A a[3]``, and what a ``std::unique_ptr<A[]>`` holds.

    C++ destroys an array's elements as the array's scope ends, the last one
    first, which is what :meth:`_destruct` does - the translated local is put
    in a ``try`` whose ``finally`` runs it (:mod:`xrdroot.pycxx.emit_vars`). The
    elements are taken out as they are destroyed, as the storage C++ gives
    back with them, so a second call has nothing left to do.
    """

    __slots__ = ()

    def _destruct(self) -> None:
        while self:
            item = self.pop()
            destruct = getattr(item, "_destruct", None)
            if destruct is not None:
                destruct()


def _object_array(
    dims: tuple[int, ...], init: Any, make: Callable[..., Any] | None
) -> list[Any]:
    out = _filled(dims, make or (lambda: None))
    for index, value in enumerate(list(init or ())[: dims[0]]):
        # ``TString names[2] = {"a", "b"}``: each literal made into the element's class.
        literal = isinstance(value, (str, int, float))
        out[index] = make(value) if make is not None and literal else value
    return out


#: What an argument for an integer parameter may be: a Python or a NumPy integer.
INTEGRAL = (int, np.integer)

#: What an argument for a floating parameter may be: any real number.
REAL = (int, float, np.integer, np.floating)


class _ObjectKind(type):
    """The kind of an argument for an object parameter: anything but a number or a string."""

    def __instancecheck__(cls, value: Any) -> bool:
        return not isinstance(value, (int, float, str, bytes, np.number))


class AN_OBJECT(metaclass=_ObjectKind):
    """What an argument for a parameter of a class type may be: an object, or a null pointer -
    so ``Track(const Track &)`` is not chosen for ``Track(1.5)`` over ``Track(Float_t)``."""


#: One function of an overload set: it, its fewest and most arguments, and their kinds.
Candidate = tuple[Callable[..., Any], int, int, tuple[Any, ...]]


class Overloaded:
    """A C++ overload set: calls go to the candidate the arguments fit, arity first.

    Each candidate is ``(function, fewest, most, kinds)``: how many arguments
    it takes with and without its defaults, and what Python types each
    argument must be (``None`` for anything). As a class attribute it binds
    like a method, so overloaded members and constructors work too.
    """

    def __init__(self, name: str, *candidates: Candidate) -> None:
        self.name = name
        self.candidates = candidates

    def __get__(self, obj: Any, owner: Any = None) -> Any:
        if obj is None:
            return self
        return lambda *args: self(obj, *args)

    def __call__(self, *args: Any) -> Any:
        fitting = [c for c in self.candidates if c[1] <= len(args) <= c[2]]
        for function, _, _, kinds in fitting:
            if all(_fits(value, kind) for value, kind in zip(args, kinds, strict=False)):
                return function(*args)
        if fitting:
            return fitting[0][0](*args)
        raise TypeError(f"no overload of {self.name} takes {len(args)} arguments")


def _fits(value: Any, kind: Any) -> bool:
    return kind is None or isinstance(value, kind)


def dynamic_cast(kind: Any, obj: Any) -> Any:
    """``dynamic_cast<T*>(p)``: ``p`` if it is a ``T``, ``None`` if it is not."""
    if isinstance(kind, type) and not isinstance(obj, kind):
        return None
    return obj


def set_item(container: Any, key: Any, value: Any) -> Any:
    """``a[i] = v`` where C++ uses its value: stores it and gives it back."""
    container[key] = value
    return value


def set_attr(obj: Any, name: str, value: Any) -> Any:
    """``o.x = v`` where C++ uses its value."""
    setattr(obj, name, value)
    return value


class Pair:
    """``std::pair``: ``first`` and ``second``, and unpacking as two."""

    __slots__ = ("first", "second")

    def __init__(self, first: Any = None, second: Any = None) -> None:
        self.first = first
        self.second = second

    def __iter__(self) -> Iterator[Any]:
        return iter((self.first, self.second))

    def __repr__(self) -> str:
        return f"Pair({self.first!r}, {self.second!r})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Pair) and tuple(self) == tuple(other)

    def __lt__(self, other: Pair) -> bool:
        return tuple(self) < tuple(other)

    __hash__ = None  # type: ignore[assignment]


def iterate(container: Any) -> Iterable[Any]:
    """What a range-for over ``container`` visits: a map's entries as pairs, anything's items.

    A ``std::string`` is Python's ``str``, whose items are one-character strings; C++'s
    elements are ``char`` values, which are numbers here, so its characters are read as
    their numbers - the same value ``s[i]`` gives, which a loop may add to or compare.
    """
    if isinstance(container, str):
        return [ord(letter) for letter in container]
    items = getattr(container, "items", None)
    if callable(items) and not isinstance(container, np.ndarray):
        return [Pair(key, value) for key, value in items()]
    python = hasattr(type(container), "__iter__")  # a library container: Python iterates it
    if python or hasattr(container, "_deref") or not hasattr(type(container), "begin"):
        return container  # type: ignore[no-any-return]
    return _walked(container)


def _walked(container: Any) -> Iterator[Any]:
    """A range-for over a class of the macro's own with ``begin()`` and ``end()``.

    Its iterators are the macro's too: ``*it`` is their ``_deref``, ``++it``
    their ``_preinc``, and ``it != end`` their ``__ne__``, as C++ calls them.
    """
    it, end = container.begin(), container.end()
    while it != end:
        yield it._deref()
        it._preinc()


def sort_range(
    container: Any, start: int, stop: Any, less: Callable[..., Any] | None = None
) -> None:
    """``std::sort(begin, end[, less])`` over ``container[start:stop]``, in place."""
    end = len(container) if stop is None else int(stop)
    values = list(container[start:end])
    if less is None:
        values.sort()
    else:
        import functools

        values.sort(key=functools.cmp_to_key(_comparison(less)))
    container[start:end] = values


def replace_range(
    container: Any, start: int, stop: Any, old: Any, new: Any
) -> None:
    """``std::replace(begin, end, old, new)`` over ``container[start:stop]``, in place.

    Every element equal to ``old`` becomes ``new``, as the algorithm's loop does; a
    ``std::string`` cannot be written where it lies, so the translator hands that one back
    to its variable instead of coming here.
    """
    end = len(container) if stop is None else int(stop)
    for index in range(int(start), end):
        if container[index] == old:
            container[index] = new


def iota_range(container: Any, start: int, stop: Any, first: Any) -> None:
    """``std::iota(begin, end, value)`` over ``container[start:stop]``, in place."""
    end = len(container) if stop is None else int(stop)
    for index, value in zip(range(int(start), end), _counting(first), strict=False):
        container[index] = value


def _counting(first: Any) -> Iterator[Any]:
    """``first, first + 1, first + 2`` ... one at a time, as far as they are asked for."""
    value = first
    while True:
        yield value
        value = value + 1


def accumulate_op(
    values: Iterable[Any], first: Any, operation: Callable[[Any, Any], Any]
) -> Any:
    """``std::accumulate(begin, end, init, op)``: ``op`` folded left over the range."""
    total = first
    for value in values:
        total = operation(total, value)
    return total


def _comparison(less: Callable[..., Any]) -> Callable[[Any, Any], int]:
    """A C++ "less than" predicate as the three-way comparison Python's sort takes."""

    def compare(a: Any, b: Any) -> int:
        if less(a, b):
            return -1
        return 1 if less(b, a) else 0

    return compare


def sorted_range(
    container: Any, start: int, stop: Any, less: Callable[..., Any] | None = None
) -> bool:
    """``std::is_sorted(begin, end[, less])`` over ``container[start:stop]``.

    C++ answers whether no element is less than the one before it, which is a weaker question
    than "is it in ascending order" for a comparator that is not a strict weak ordering: an
    unordered comparator answers true, and C++ answers the same. ``less`` is a C++ predicate
    (``less(a, b)``), so the comparison is ``not less(later, earlier)``.
    """
    end = len(container) if stop is None else int(stop)
    values = list(container[start:end])
    if less is None:
        return all(not (later < earlier) for earlier, later in itertools.pairwise(values))
    return all(not less(later, earlier) for earlier, later in itertools.pairwise(values))


def reverse_range(container: Any, start: int, stop: Any) -> None:
    """``std::reverse(begin, end)``, in place."""
    end = len(container) if stop is None else int(stop)
    container[start:end] = list(container[start:end])[::-1]


def generate_range(container: Any, start: int, stop: Any, generate: Callable[[], Any]) -> None:
    """``std::generate(begin, end, gen)``: a call of ``gen`` into each element, in order."""
    end = len(container) if stop is None else int(stop)
    for at in range(start, end):
        container[at] = generate()


def clamp(value: Any, low: Any, high: Any) -> Any:
    """``std::clamp(v, lo, hi)``: ``v`` itself, or the bound it is past.

    C++ requires ``lo <= hi``; the order is the program's, so it is not checked here.
    """
    if value < low:
        return low
    return high if high < value else value


def fill_range(container: Any, start: int, stop: Any, value: Any) -> None:
    """``std::fill(begin, end, value)``: every slot of the range given ``value``."""
    end = len(container) if stop is None else int(stop)
    for at in range(int(start), end):
        container[at] = value


def for_each_range(container: Any, start: int, stop: Any, op: Callable[[Any], Any]) -> Any:
    """``std::for_each(begin, end, f)``: ``f`` of each element, and ``f`` handed back."""
    end = len(container) if stop is None else int(stop)
    for at in range(int(start), end):
        op(container[at])
    return op


def count_range(container: Any, start: int, stop: Any, value: Any) -> int:
    """``std::count(begin, end, value)``: how many elements equal ``value``."""
    end = len(container) if stop is None else int(stop)
    return sum(1 for one in list(container[start:end]) if one == value)


def count_if_range(container: Any, start: int, stop: Any, predicate: Callable[[Any], Any]) -> int:
    """``std::count_if(begin, end, pred)``: how many elements ``pred`` holds for."""
    end = len(container) if stop is None else int(stop)
    return sum(1 for one in list(container[start:end]) if predicate(one))


def rotate_range(container: Any, start: int, stop: Any, middle: int) -> None:
    """``std::rotate(begin, middle, end)``: the range turned left so ``middle`` comes first."""
    end = len(container) if stop is None else int(stop)
    items = list(container[start:end])
    at = int(middle) - int(start)
    container[start:end] = items[at:] + items[:at]


def nth_element_range(container: Any, start: int, stop: Any, nth: int) -> None:
    """``std::nth_element(begin, nth, end)``: the element ``nth`` will hold, before it too.

    C++ leaves the rest unordered; sorting the whole range is one order that satisfies
    what ``nth_element`` promises - no element before ``nth`` is greater than it.
    """
    end = len(container) if stop is None else int(stop)
    container[start:end] = sorted(container[start:end])


def partial_sort_range(container: Any, start: int, stop: Any, middle: int) -> None:
    """``std::partial_sort(begin, middle, end)``: the smallest ``middle - begin`` in order.

    Sorting the whole range leaves that prefix as ``partial_sort`` does.
    """
    end = len(container) if stop is None else int(stop)
    container[start:end] = sorted(container[start:end])


def inner_product_range(
    container: Any, start: int, stop: Any, other: Any, first: Any
) -> Any:
    """``std::inner_product(a, b, c, init)``: the init plus each ``a[i] * c[i]``."""
    end = len(container) if stop is None else int(stop)
    total = first
    for mine, theirs in zip(list(container[start:end]), list(other), strict=False):
        total = total + mine * theirs
    return total


def find_range(container: Any, start: int, stop: Any, value: Any) -> Any:
    """``std::find(begin, end, value)``: an iterator at the first match, or ``end``."""
    from .containers import _VectorIterator

    end = len(container) if stop is None else int(stop)
    for at in range(int(start), end):
        if container[at] == value:
            return _VectorIterator(container, at)
    return _VectorIterator(container, end)


def unique_range(container: Any, start: int, stop: Any) -> Any:
    """``std::unique(begin, end)``: each run of equal neighbours cut to one, in place.

    An iterator at the end of what is left is the answer, which the erase-remove idiom
    hands to ``erase``; the elements past it keep the values C++ leaves there, which
    ``erase`` then cuts off.
    """
    from .containers import _VectorIterator

    end = len(container) if stop is None else int(stop)
    items = list(container[start:end])
    kept: list[Any] = []
    for item in items:
        if not kept or kept[-1] != item:
            kept.append(item)
    container[start:end] = kept + items[len(kept) :]
    return _VectorIterator(container, int(start) + len(kept))


def remove_range(container: Any, start: int, stop: Any, value: Any) -> Any:
    """``std::remove(begin, end, value)``: the others moved down, an iterator at the new end.

    C++ leaves the removed slots holding whatever the moves left there, which ``erase``
    then cuts off - so this answers the end of what is kept and leaves the tail alone.
    """
    from .containers import _VectorIterator

    end = len(container) if stop is None else int(stop)
    items = list(container[start:end])
    kept = [item for item in items if item != value]
    container[start:end] = kept + items[len(kept) :]
    return _VectorIterator(container, int(start) + len(kept))


def every_range(container: Any, start: int, stop: Any, predicate: Any, which: str) -> bool:
    """``std::all_of``, ``std::any_of``, ``std::none_of``: what the predicate says of the range."""
    end = len(container) if stop is None else int(stop)
    answers = [bool(predicate(one)) for one in list(container[start:end])]
    if which == "all_of":
        return all(answers)
    return any(answers) if which == "any_of" else not any(answers)


def lower_bound_range(container: Any, start: int, stop: Any, value: Any) -> Any:
    """``std::lower_bound(begin, end, value)``: an iterator at the first element not less."""
    from .containers import _VectorIterator

    end = len(container) if stop is None else int(stop)
    items = list(container[start:end])
    return _VectorIterator(container, int(start) + bisect.bisect_left(items, value))


def binary_search_range(container: Any, start: int, stop: Any, value: Any) -> bool:
    """``std::binary_search(begin, end, value)``: whether the sorted range holds ``value``."""
    at = lower_bound_range(container, start, stop, value)._position
    end = len(container) if stop is None else int(stop)
    return bool(at < end and container[at] == value)


def extreme_range(
    container: Any, start: int, stop: Any, greater: bool = False
) -> Any:
    """``std::max_element`` or ``std::min_element``: the place of the first extreme."""
    from .containers import _VectorIterator

    end = len(container) if stop is None else int(stop)
    items = list(container[start:end])
    found = 0
    for at, value in enumerate(items):
        if (value > items[found]) if greater else (value < items[found]):
            found = at
    return _VectorIterator(container, int(start) + found)


def shuffle_range(
    container: Any, start: int, stop: Any, engine: Any = None
) -> None:
    """``std::shuffle(begin, end, g)``: each element swapped with one drawn before it.

    The engine is the one the macro named - ``std::default_random_engine`` when it gave
    none, which C++ has no overload for but a shuffle without one plainly means - and
    each step draws one word and scales it into ``[0, i]``, as
    ``std::uniform_int_distribution`` does over that engine's own range.
    """
    from .random import default_random_engine

    spread = default_random_engine() if engine is None else engine
    low, span = int(spread.min()), int(spread.max()) - int(spread.min()) + 1
    end = len(container) if stop is None else int(stop)
    for at in range(end - 1, start, -1):
        chosen = start + int((float(spread()) - low) / span * (at - start + 1))
        container[at], container[chosen] = container[chosen], container[at]


def next_permutation_range(container: Any, start: int, stop: Any) -> bool:
    """``std::next_permutation(begin, end)``: the next permutation in place; ``False``
    when the range was the last one, which is then rewound to its first, as C++ does."""
    end = len(container) if stop is None else int(stop)
    items = list(container[start:end])
    pivot = len(items) - 2
    while pivot >= 0 and not items[pivot] < items[pivot + 1]:
        pivot -= 1
    if pivot < 0:
        container[start:end] = items[::-1]
        return False
    successor = len(items) - 1
    while not items[pivot] < items[successor]:
        successor -= 1
    items[pivot], items[successor] = items[successor], items[pivot]
    items[pivot + 1:] = items[pivot + 1:][::-1]
    container[start:end] = items
    return True


class CppException(Exception):
    """A C++ ``throw`` of anything: the value thrown, and ``what()`` as ``std::exception`` has."""

    def __init__(self, value: Any = None) -> None:
        super().__init__(value)
        self.value = value

    def what(self) -> str:
        what = getattr(self.value, "what", None)
        return str(what() if callable(what) else self.value)


class CppOutOfRange(CppException, IndexError):
    """A ``std::out_of_range``: libc++ throws one whose ``what()`` names the container - a
    ``vector``'s ``at()`` is ``"vector"``, a ``map``'s ``"map::at"`` - and a catch clause of
    that type catches it as C++ does."""


class CppRuntimeError(RuntimeError):
    """A ``std::runtime_error`` a library throws to C++ code: caught as one, its message
    ``what()``."""

    def what(self) -> str:
        return str(self.args[0]) if self.args else ""


class CppInvalidArgument(ValueError):
    """A ``std::invalid_argument`` a library throws to C++ code: caught as one, its message
    ``what()``."""

    def what(self) -> str:
        return str(self.args[0]) if self.args else ""


def caught_value(exception: Any) -> Any:
    """What a ``catch`` clause binds when its type is the value's own - a struct the program
    throws, or an ``int``: the value that was thrown, not the wrapper it travels in."""
    return getattr(exception, "value", exception)


def throw(value: Any = None) -> Any:
    """``throw value`` where C++ allows it as an expression, in a ``?:``."""
    if isinstance(value, BaseException):
        raise value
    raise CppException(value)


def pointee(pointer: Any, name: str) -> Any:
    """``p.release()`` or ``p.get()`` when the type of ``p`` was not known: the object's own
    method if it has one, else the object - which is what a smart pointer holds here."""
    method = getattr(pointer, name, None)
    return method() if callable(method) else pointer


def preinc(ref: Any, delta: Any) -> Any:
    """``++x`` of something held by reference: add, store, give back the new value."""
    ref.value = ref.value + delta
    return ref.value


def postinc(ref: Any, delta: Any) -> Any:
    """``x++`` of something held by reference: add and store, give back the old value."""
    old = ref.value
    ref.value = old + delta
    return old


def _operator(name: str) -> Callable[..., Any]:
    """:mod:`operator`'s function for ``name``: ``add``, or ``and_`` for ``and``."""
    found: Callable[..., Any] = getattr(operator, name, None) or getattr(operator, name + "_")
    return found


#: The operators a class converting to a number takes as that number does, by method: each
#: with how many operands it has, and whether its object is the right one (``1 + s``).
CONVERTED: dict[str, tuple[Callable[..., Any], int, bool]] = {
    **{f"__{name}__": (_operator(name), 2, False) for name in
       "add sub mul truediv floordiv mod lt le gt ge and or xor lshift rshift".split()},
    **{f"__r{name}__": (_operator(name), 2, True) for name in
       "add sub mul truediv floordiv mod and or xor".split()},
    "__neg__": (operator.neg, 1, False),
    "__pos__": (operator.pos, 1, False),
}


def _number(obj: Any) -> Any:
    """The number a convertible object is: by the conversion its class itself has."""
    return getattr(obj, type(obj)._cxx_number_)()


def convertible(cls: type) -> type:
    """A class with ``operator int()`` or ``operator double()``: in arithmetic and as a
    number, it is that number, as C++ converts it - unless it has the operator itself.
    ``==`` stays the object's: a pointer to one compares as a pointer."""
    own = _own(cls)
    integer = "__int__" in own
    cls._cxx_number_ = "__int__" if integer else "__float__"  # type: ignore[attr-defined]
    for name, method in _made(cls, integer).items():
        if name not in own or name == "__index__":
            setattr(cls, name, method)
    return cls


def _own(cls: type) -> set[str]:
    """What a class and its bases define themselves - not what every object has."""
    return {name for klass in cls.__mro__ if klass is not object for name in vars(klass)}


def _made(cls: type, integer: bool) -> dict[str, Callable[..., Any]]:
    """The methods a convertible class is given: its other conversion, and the operators."""
    made = {"__index__": cls.__int__} if integer else {}  # type: ignore[attr-defined]
    made["__float__" if integer else "__int__"] = _as(float if integer else int)
    for name, (apply, operands, reflected) in CONVERTED.items():
        made[name] = _converted(apply, operands, reflected)
    return made


def _as(kind: type) -> Callable[[Any], Any]:
    return lambda self: kind(_number(self))


def _converted(apply: Callable[..., Any], operands: int, reflected: bool) -> Callable[..., Any]:
    """An operator of a convertible object, done on the number it is."""
    if operands == 1:
        return lambda self: apply(_number(self))
    if reflected:
        return lambda self, other: apply(_operand(other), _number(self))
    return lambda self, other: apply(_number(self), _operand(other))


def _operand(value: Any) -> Any:
    """The other side of an operation: a number, or an object converting to one."""
    return _number(value) if hasattr(type(value), "_cxx_number_") else value


class function_template:
    """A function template written once for every use, which a library - PyROOT's
    ``ROOT.f["ULong64_t"]`` - may also ask for an instance of by its arguments: that is
    the same function, as Python's values carry their own types."""

    def __init__(self, function: Callable[..., Any]) -> None:
        self.function = function
        functools.update_wrapper(self, function)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.function(*args, **kwargs)

    def __getitem__(self, arguments: Any) -> Callable[..., Any]:
        return self.function


# -- the algorithm families: bounds, merges, partitions, heaps ------------------------


def _ends(container: Any, start: Any, stop: Any) -> tuple[int, int]:
    """The half-open ``[start, stop)`` of ``container``, ``stop`` being ``None`` for its end."""
    return int(start), len(container) if stop is None else int(stop)


def _before(less: Callable[..., Any] | None, first: Any, second: Any) -> bool:
    """Does ``first`` order before ``second``: by ``less`` if given, else by ``<``."""
    return bool(less(first, second)) if less is not None else bool(first < second)


def _place(container: Any, at: int) -> Any:
    """The iterator at ``at`` in ``container``, which is a vector iterator wherever one is
    asked for: ``lower_bound`` and its kin answer one, and a caller subtracts its begin."""
    from .containers import _VectorIterator

    return _VectorIterator(container, at)


def upper_bound_place(container: Any, start: Any, stop: Any, value: Any, less: Any = None) -> Any:
    """``std::upper_bound(begin, end, value)``: an iterator at the first element that is after."""
    begin, end = _ends(container, start, stop)
    found = begin
    while found < end and not _before(less, value, container[found]):
        found += 1
    return _place(container, found)


def lower_bound_place(container: Any, start: Any, stop: Any, value: Any, less: Any = None) -> Any:
    """``std::lower_bound(begin, end, value)`` with a comparator: the first element not before."""
    begin, end = _ends(container, start, stop)
    if less is None:
        return lower_bound_range(container, start, stop, value)
    found = begin
    while found < end and _before(less, container[found], value):
        found += 1
    return _place(container, found)


def equal_bounds(container: Any, start: Any, stop: Any, value: Any, less: Any = None) -> Pair:
    """``std::equal_range(begin, end, value)``: the two iterators bounding the equal run."""
    low = lower_bound_place(container, start, stop, value, less)
    high = upper_bound_place(container, start, stop, value, less)
    return Pair(low, high)


def merged_range(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any, sstop: Any,
    target: Any, at: Any, less: Any = None,
) -> Any:  # fmt: skip
    """``std::merge(first, last, first2, last2, out)``: the two sorted ranges merged into ``out``.

    Each element is written through the destination as ``std::copy`` writes, so an iterator, an
    array or a ``back_inserter`` all take it.
    """
    left = list(first[fstart:fstop])
    right = list(second[sstart:sstop])
    made: list[Any] = []
    while left and right:
        take_left = not _before(less, right[0], left[0])
        made.append(left.pop(0) if take_left else right.pop(0))
    made.extend(left)
    made.extend(right)
    return _written(target, at, made)


def _written(target: Any, at: Any, values: list[Any]) -> Any:
    """``values`` written through ``target`` from ``at``, as the standard's algorithms write."""
    for offset, value in enumerate(values):
        target[int(at) + offset] = value
    return target


def set_range(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any, sstop: Any,
    target: Any, at: Any, which: str, less: Any = None,
) -> Any:  # fmt: skip
    """``std::set_union`` and its kin: two sorted ranges combined into ``out``, as C++ defines them.

    The merge keeps the first range's copy of an element both hold, which is what the standard
    says of ``set_union`` and ``set_intersection``; a difference keeps what ``second`` lacks, and
    the symmetric difference what exactly one of them has.
    """
    left = list(first[fstart:fstop])
    right = list(second[sstart:sstop])
    kept = _combined(left, right, which, less)
    return _written(target, at, kept)


#: The operations for which what remains of the first range after the merge is kept.
FIRST_TAIL = frozenset({"union", "difference", "symmetric_difference"})
#: The operations for which what remains of the second range is kept.
SECOND_TAIL = frozenset({"union", "symmetric_difference"})


def _combined(left: list[Any], right: list[Any], which: str, less: Any) -> list[Any]:
    """The elements two sorted ranges leave for ``which``: the merge, taking from each in turn.

    They are consumed from the front, so the caller's lists are empty afterwards - which is what
    lets the two tails be appended once the merge has run out of one of them.
    """
    kept: list[Any] = []
    while left and right:
        if _before(less, left[0], right[0]):
            _take(kept, left.pop(0), which in ("union", "difference", "symmetric_difference"))
        elif _before(less, right[0], left[0]):
            _take(kept, right.pop(0), which in ("union", "symmetric_difference"))
        else:  # the same element in both: ``union`` and ``intersection`` keep the first's
            _take(kept, left[0], which in ("union", "intersection"))
            left.pop(0)
            right.pop(0)
    kept.extend(left if which in FIRST_TAIL else [])
    kept.extend(right if which in SECOND_TAIL else [])
    return kept


def _take(kept: list[Any], value: Any, wanted: bool) -> None:
    """``value`` kept when ``wanted``: the one line every branch of the merge shares."""
    if wanted:
        kept.append(value)


def includes_range(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any, sstop: Any, less: Any = None
) -> bool:
    """``std::includes``: is every element of the second sorted range in the first one?"""
    left = list(first[fstart:fstop])
    right = list(second[sstart:sstop])
    while right:
        if not left:
            return False
        if _before(less, right[0], left[0]):
            return False
        if not _before(less, left[0], right[0]):
            right.pop(0)
        left.pop(0)
    return True


def partition_range(
    container: Any, start: Any, stop: Any, predicate: Callable[[Any], Any]
) -> Any:
    """``std::partition`` and ``std::stable_partition``: the ones the predicate takes first.

    One pass keeps each part in the order it had, which the standard asks of
    ``stable_partition`` and leaves free for ``partition``: a caller of either gets a range
    split where the predicate first says ``false``, and an iterator at that place.
    """
    begin, end = _ends(container, start, stop)
    items = list(container[begin:end])
    taken = [item for item in items if predicate(item)]
    container[begin:end] = taken + [item for item in items if not predicate(item)]
    return _place(container, begin + len(taken))


def is_partitioned_range(
    container: Any, start: Any, stop: Any, predicate: Callable[[Any], Any]
) -> bool:
    """``std::is_partitioned``: no element the predicate takes after one it does not."""
    begin, end = _ends(container, start, stop)
    seen_other = False
    for item in container[begin:end]:
        if predicate(item):
            if seen_other:
                return False
        else:
            seen_other = True
    return True


def partition_point_range(
    container: Any, start: Any, stop: Any, predicate: Callable[[Any], Any]
) -> Any:
    """``std::partition_point``: where the range the predicate takes ends."""
    begin, end = _ends(container, start, stop)
    found = begin
    while found < end and predicate(container[found]):
        found += 1
    return _place(container, found)


def _sift_down(items: list[Any], top: int, size: int, less: Any) -> None:
    """One step of a heap's repair: the hole at ``top`` filled by the larger child, downwards."""
    hole = top
    while True:
        child = 2 * hole + 1
        if child >= size:
            return
        if child + 1 < size and _before(less, items[child], items[child + 1]):
            child += 1
        if not _before(less, items[hole], items[child]):
            return
        items[hole], items[child] = items[child], items[hole]
        hole = child


def _heap_made(items: list[Any], less: Any) -> None:
    """A range made a heap in C++'s order: the element ``less`` ranks highest at the top."""
    for top in range(len(items) // 2 - 1, -1, -1):
        _sift_down(items, top, len(items), less)


def make_heap_range(container: Any, start: Any, stop: Any, less: Any = None) -> None:
    """``std::make_heap(begin, end)``: the range arranged as a heap, in place."""
    begin, end = _ends(container, start, stop)
    items = list(container[begin:end])
    _heap_made(items, less)
    container[begin:end] = items


def push_heap_range(container: Any, start: Any, stop: Any, less: Any = None) -> None:
    """``std::push_heap``: the element a caller appended sifted up into the heap."""
    begin, end = _ends(container, start, stop)
    items = list(container[begin:end])
    hole = len(items) - 1
    while hole > 0:
        parent = (hole - 1) // 2
        if not _before(less, items[parent], items[hole]):
            break
        items[parent], items[hole] = items[hole], items[parent]
        hole = parent
    container[begin:end] = items


def pop_heap_range(container: Any, start: Any, stop: Any, less: Any = None) -> None:
    """``std::pop_heap``: the top moved to the last place, the rest made a heap again."""
    begin, end = _ends(container, start, stop)
    items = list(container[begin:end])
    items[0], items[-1] = items[-1], items[0]
    _sift_down(items, 0, len(items) - 1, less)
    container[begin:end] = items


def sort_heap_range(container: Any, start: Any, stop: Any, less: Any = None) -> None:
    """``std::sort_heap``: the heap's elements moved out one at a time, which sorts the range."""
    begin, end = _ends(container, start, stop)
    items = list(container[begin:end])
    size = len(items)
    while size > 1:
        items[0], items[size - 1] = items[size - 1], items[0]
        size -= 1
        _sift_down(items, 0, size, less)
    container[begin:end] = items


def is_heap_range(container: Any, start: Any, stop: Any, less: Any = None) -> bool:
    """``std::is_heap``: is the range a heap in the order ``less`` gives it?"""
    return int(is_heap_until_range(container, start, stop, less)._position) == _ends(
        container, start, stop
    )[1]  # fmt: skip


def is_heap_until_range(container: Any, start: Any, stop: Any, less: Any = None) -> Any:
    """``std::is_heap_until``: an iterator at the first element that breaks the heap's order."""
    begin, end = _ends(container, start, stop)
    for at in range(begin + 1, end):
        if _before(less, container[(at - 1) // 2], container[at]):
            return _place(container, at)
    return _place(container, end)


def minmax_element_range(container: Any, start: Any, stop: Any, less: Any = None) -> Pair:
    """``std::minmax_element``: the first smallest and the last largest, as a pair of iterators."""
    begin, end = _ends(container, start, stop)
    smallest = largest = begin
    for at in range(begin, end):
        if _before(less, container[at], container[smallest]):
            smallest = at
        if not _before(less, container[at], container[largest]):
            largest = at
    return Pair(_place(container, smallest), _place(container, largest))


def minmax_value(first: Any, second: Any, less: Any = None) -> Pair:
    """``std::minmax(a, b)``: the smaller then the larger, as the pair C++ answers."""
    if _before(less, second, first):
        return Pair(second, first)
    return Pair(first, second)


def minmax_range(container: Any, start: Any, stop: Any, less: Any = None) -> Pair:
    """``std::minmax({...})``: the smallest and the largest of a braced range."""
    begin, end = _ends(container, start, stop)
    items = list(container[begin:end])
    if not items:
        raise CppInvalidArgument("std::minmax of an empty range")
    smallest = largest = items[0]
    for item in items[1:]:
        if _before(less, item, smallest):
            smallest = item
        if not _before(less, item, largest):
            largest = item
    return Pair(smallest, largest)


def lexicographical_range(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any, sstop: Any, less: Any = None
) -> bool:
    """``std::lexicographical_compare``: the first range before the second, element by element."""
    left = list(first[fstart:fstop])
    right = list(second[sstart:sstop])
    for one, other in zip(left, right, strict=False):
        if _before(less, one, other):
            return True
        if _before(less, other, one):
            return False
    return len(left) < len(right)


def equal_values(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any, sstop: Any, predicate: Any = None
) -> bool:
    """``std::equal`` over two ranges, with the predicate when one is given."""
    left = list(first[fstart:fstop])
    right = list(second[sstart:sstop])
    if len(left) != len(right):
        return False
    if predicate is None:
        return left == right
    return all(bool(predicate(one, other)) for one, other in zip(left, right, strict=False))


def mismatch_range(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any, sstop: Any, predicate: Any = None
) -> Pair:
    """``std::mismatch``: the two places the ranges first differ, as a pair of iterators."""
    left = list(first[fstart:fstop])
    right = list(second[sstart:sstop])
    at = 0
    while at < len(left) and at < len(right):
        same = (
            left[at] == right[at] if predicate is None else bool(predicate(left[at], right[at]))
        )  # fmt: skip
        if not same:
            break
        at += 1
    return Pair(_place(first, int(fstart) + at), _place(second, int(sstart) + at))


def find_first_of_range(
    container: Any, start: Any, stop: Any, other: Any, ostart: Any, ostop: Any,
    predicate: Any = None,
) -> Any:  # fmt: skip
    """``std::find_first_of``: the first element of the range that the other range holds too."""
    begin, end = _ends(container, start, stop)
    wanted = list(other[ostart:ostop])
    for at in range(begin, end):
        if any(
            (container[at] == item) if predicate is None else bool(predicate(container[at], item))
            for item in wanted
        ):  # fmt: skip
            return _place(container, at)
    return _place(container, end)


def search_range(
    container: Any, start: Any, stop: Any, other: Any, ostart: Any, ostop: Any,
    predicate: Any = None,
) -> Any:  # fmt: skip
    """``std::search``: where the other range first appears in the range, as ``strstr`` does."""
    begin, end = _ends(container, start, stop)
    needle = list(other[ostart:ostop])
    for at in range(begin, end + 1):
        found = list(container[at:at + len(needle)])
        same = (
            found == needle if predicate is None
            else all(bool(predicate(one, two)) for one, two in zip(found, needle, strict=False))
        )  # fmt: skip
        if same and len(found) == len(needle):
            return _place(container, at)
    return _place(container, end)


def find_end_range(
    container: Any, start: Any, stop: Any, other: Any, ostart: Any, ostop: Any,
    predicate: Any = None,
) -> Any:  # fmt: skip
    """``std::find_end``: where the other range *last* appears - ``end`` when it does not."""
    begin, end = _ends(container, start, stop)
    needle = list(other[ostart:ostop])
    found = end
    for at in range(begin, end + 1):
        window = list(container[at:at + len(needle)])
        same = (
            window == needle if predicate is None
            else all(bool(predicate(one, two)) for one, two in zip(window, needle, strict=False))
        )  # fmt: skip
        if same and len(window) == len(needle):
            found = at
    return _place(container, found)


def adjacent_find_range(
    container: Any, start: Any, stop: Any, predicate: Any = None
) -> Any:
    """``std::adjacent_find``: the first element that matches the one after it."""
    begin, end = _ends(container, start, stop)
    for at in range(begin, end - 1):
        same = (
            container[at] == container[at + 1] if predicate is None
            else bool(predicate(container[at], container[at + 1]))
        )  # fmt: skip
        if same:
            return _place(container, at)
    return _place(container, end)


def unique_copy_range(
    source: Any, start: Any, stop: Any, target: Any, at: Any, predicate: Any = None
) -> Any:
    """``std::unique_copy``: the runs of the range cut to one each, written into ``out``."""
    kept: list[Any] = []
    for item in list(source[start:stop]):
        if kept:
            same = kept[-1] == item if predicate is None else bool(predicate(kept[-1], item))
            if same:
                continue
        kept.append(item)
    return _written(target, at, kept)


def copy_if_range(
    source: Any, start: Any, stop: Any, target: Any, at: Any, predicate: Callable[[Any], Any]
) -> Any:
    """``std::copy_if``: the elements the predicate takes, written into ``out``."""
    return _written(target, at, [item for item in list(source[start:stop]) if predicate(item)])


def remove_if_range(
    container: Any, start: Any, stop: Any, predicate: Callable[[Any], Any]
) -> Any:
    """``std::remove_if``: what the predicate does not take moved down, an iterator at its end."""
    begin, end = _ends(container, start, stop)
    kept = [item for item in list(container[begin:end]) if not predicate(item)]
    container[begin:begin + len(kept)] = kept
    return _place(container, begin + len(kept))


def replace_if_range(
    container: Any, start: Any, stop: Any, predicate: Callable[[Any], Any], value: Any
) -> None:
    """``std::replace_if``: every element the predicate takes made ``value``."""
    begin, end = _ends(container, start, stop)
    for at in range(begin, end):
        if predicate(container[at]):
            container[at] = value


def move_range(source: Any, start: Any, stop: Any, target: Any, at: Any) -> Any:
    """``std::move(first, last, out)``, the algorithm: the range written to ``out``."""
    return _written(target, at, [value_copy(item) for item in list(source[start:stop])])


def swap_ranges_range(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any
) -> Any:
    """``std::swap_ranges``: each element of the range swapped with the other's; the other's end."""
    begin, end = _ends(first, fstart, fstop)
    for offset in range(end - begin):
        first[begin + offset], second[int(sstart) + offset] = (
            second[int(sstart) + offset], first[begin + offset])  # fmt: skip
    return _place(second, int(sstart) + (end - begin))


def transform_binary_range(
    first: Any, fstart: Any, fstop: Any, second: Any, sstart: Any,
    target: Any, at: Any, op: Callable[[Any, Any], Any],
) -> Any:  # fmt: skip
    """``std::transform(first, last, first2, out, op)``: ``op`` of a pair from both ranges."""
    left = list(first[fstart:fstop])
    right = list(second[sstart:int(sstart) + len(left)])
    return _written(target, at, [op(one, other) for one, other in zip(left, right, strict=False)])


# -- ``<numeric>``: the scans and the two number-theoretic functions ------------------


def partial_sum_range(
    source: Any, start: Any, stop: Any, target: Any, at: Any, op: Any = None
) -> Any:
    """``std::partial_sum``: each element replaced by the sum of the range's start up to it."""
    running: Any = None
    made: list[Any] = []
    for item in list(source[start:stop]):
        running = item if running is None else (op(running, item) if op is not None
                                                else running + item)  # fmt: skip
        made.append(running)
    return _written(target, at, made)


def adjacent_difference_range(
    source: Any, start: Any, stop: Any, target: Any, at: Any, op: Any = None
) -> Any:
    """``std::adjacent_difference``: each element replaced by itself less the one before it."""
    previous: Any = None
    made: list[Any] = []
    for item in list(source[start:stop]):
        made.append(item if previous is None else (op(item, previous) if op is not None
                                                   else item - previous))  # fmt: skip
        previous = item
    return _written(target, at, made)


def reduce_range(container: Any, start: Any, stop: Any, first: Any, op: Any = None) -> Any:
    """``std::reduce``: the range folded left, in the order it is read."""
    total = first
    for item in list(container[start:stop]):
        total = op(total, item) if op is not None else total + item
    return total


def transform_reduce_range(
    container: Any, start: Any, stop: Any, first: Any, fold: Any = None, convert: Any = None
) -> Any:
    """``std::transform_reduce``: each element converted, then folded into the first value."""
    total = first
    for item in list(container[start:stop]):
        value = convert(item) if convert is not None else item
        total = fold(total, value) if fold is not None else total + value
    return total


def exclusive_scan_range(
    container: Any, start: Any, stop: Any, target: Any, at: Any, first: Any, op: Any = None
) -> Any:
    """``std::exclusive_scan``: the running sum *before* each element, starting at ``first``."""
    running = first
    made: list[Any] = []
    for item in list(container[start:stop]):
        made.append(running)
        running = op(running, item) if op is not None else running + item
    return _written(target, at, made)


def inclusive_scan_range(
    container: Any, start: Any, stop: Any, target: Any, at: Any, op: Any = None
) -> Any:
    """``std::inclusive_scan``: the running sum *including* each element."""
    running: Any = None
    made: list[Any] = []
    for item in list(container[start:stop]):
        running = item if running is None else (op(running, item) if op is not None
                                                else running + item)  # fmt: skip
        made.append(running)
    return _written(target, at, made)


def greatest_common_divisor(first: int, second: int) -> int:
    """``std::gcd``: the greatest common divisor, always non-negative, as C++ defines it."""
    left, right = abs(int(first)), abs(int(second))
    while right:
        left, right = right, left % right
    return left


def least_common_multiple(first: int, second: int) -> int:
    """``std::lcm``: the least common multiple, zero when either is zero, as C++ defines it."""
    left, right = abs(int(first)), abs(int(second))
    if left == 0 or right == 0:
        return 0
    return left // greatest_common_divisor(left, right) * right


def midpoint(first: Any, second: Any) -> Any:
    """``std::midpoint(a, b)``: the value halfway between, rounded towards ``a`` for integers."""
    if isinstance(first, int) and isinstance(second, int):
        return first + int((second - first) / 2)  # C++ truncates the half towards ``first``
    return (first + second) / 2
