"""``ROOT::Math``'s fixed-size vectors and matrices: ``SVector<T, D>``, ``SMatrix<T, D1, D2>``.

A C++ macro writes the shape into the type, ``SVector<float, 3>``, which a Python class cannot:
the translator turns that into a subscript, ``SVector['float', 3]``, and subscripting a class
here makes - once, cached - a subclass carrying the element type and the dimensions. What is
stored is one flat list of numbers, so the arithmetic is plain Python arithmetic and no NumPy
dtype decides what ``float`` means for a matrix ROOT would have kept in single precision.

``SMatrix<float, 3>`` with one dimension is ROOT's symmetric matrix, and an explicit
``MatRepSym``/``MatRepStd`` fourth template argument says which representation, exactly as
ROOT defaults it.

The free functions a macro calls unqualified in ``ROOT::Math`` - ``Transpose``, ``Similarity``,
``Mag``, ``Cross``, ``Square``, ``Times`` - are here beside the classes, because what they do
is what the classes hold and nothing above this layer decides it.
"""

from __future__ import annotations

import copy
import math
import typing as _typing
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np

from ...cppstd.cells import store

__all__ = [
    "SMatrixNoInit",
    "RowOffsets",
    "Inverter",
    "FastInverter",
    "meta_dot",
    "meta_mag",
    "meta_row_dot",
    "meta_col_dot",
    "meta_matrix_dot",
    "MatRepStd",
    "MatRepSym",
    "SMatrix",
    "SMatrixIdentity",
    "SVector",
    "AssignSym",
    "Cross",
    "Dot",
    "Mag",
    "Mag2",
    "Similarity",
    "SimilarityT",
    "Square",
    "Times",
    "Transpose",
    "Unit",
]


def _text(value: Any) -> str:
    """One number as a C++ stream writes it at its default precision, which is what ROOT's
    ``operator<<`` for these classes prints."""
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    return f"{float(value):g}"


def _is_number(value: Any) -> bool:
    """Whether ``value`` is a number rather than something a vector can be filled from."""
    return isinstance(value, (int, float, np.integer, np.floating))


def _is_dimension(value: Any) -> bool:
    """Whether ``value`` is a dimension a subscript gave, rather than the element type or the
    representation - which are names, and travel as C++ text. A translated type hands its sizes
    over as the digits of ``SMatrix<double,3,3>``, so those count too."""
    if isinstance(value, str):
        return value.strip().isdigit()
    return isinstance(value, (int, np.integer))


def _triangle_size(size: int) -> int:
    """How many values the upper triangle of a symmetric ``size`` by ``size`` matrix holds:
    what its iterators hand over, where a matrix that stores every element hands over all
    ``size * size`` of them."""
    return size * (size + 1) // 2


def _upto(first: Any, last: Any) -> list[Any]:
    """The numbers from one cursor up to another of the same container, stepped the way C++
    steps one: ``*it`` reads and ``++it`` moves on, which is what a ``std::vector``'s iterator
    and the one here both do."""
    found: list[Any] = []
    at = copy.copy(first)  # the caller's cursor keeps its own position
    while at != last:
        found.append(at.__deref__())
        at += 1
    return found


def _counted(first: Any, last: Any) -> list[Any]:
    """The numbers between two C pointers: ``SMatrix<T,D>(a, size)`` hands over the array and a
    count, ``SMatrix<T,D>(begin, end)`` two pointers into one array - which the translator
    writes as two slices, ``d`` and ``d + 9`` - and ``std::vector<T>(v.begin(), v.end())`` two
    iterators of another container, which are stepped."""
    if _is_number(last):
        return list(first)[: int(last)]
    if not (hasattr(first, "__len__") and hasattr(last, "__len__")):
        return _upto(first, last)
    return _spanning(list(first), list(last))


def _spanning(whole: list[Any], rest: list[Any]) -> list[Any]:
    """The head of one array a second slice of the same array ends: ``d`` and ``d + 9`` differ
    by what is left after the nine elements they name."""
    if len(rest) >= len(whole) or whole[len(whole) - len(rest) :] != rest:
        raise TypeError(
            "an SVector or SMatrix is built from a sequence, from a pointer and a count, or "
            "from two pointers into one array, and these two arguments are none of those"
        )
    return whole[: len(whole) - len(rest)]


def _selected(values: tuple[Any, ...]) -> list[Any]:
    """The numbers a constructor's arguments name: one sequence to copy - also when it is one
    half of a ``(pointer, count)`` or ``(begin, end)`` pair - or one number per element."""
    if len(values) == 1 and not _is_number(values[0]):
        return list(values[0])
    if len(values) == 2 and not _is_number(values[0]):
        return _counted(values[0], values[1])
    return list(values)


class _Templated:
    """A method a macro may also name with a result type, ``m.SubRow<SVector<double,2>>(0, 1)``:
    the translator writes that as a subscript on the method, ``m.SubRow[SVector['double', 2]]
    (0, 1)``, so the attribute has to take one before it is called. The type is not passed on -
    these methods take their shape from where they start, the remainder of the row or column -
    and an ordinary ``m.Row(0)`` reaches the same call through ``__call__``."""

    def __init__(self, method: Callable[..., Any]) -> None:
        self._method = method
        self.__doc__ = method.__doc__
        self.__name__ = method.__name__

    def __get__(self, instance: Any, owner: Any = None) -> _Templated:
        return type(self)(self._method.__get__(instance, owner))

    def __getitem__(self, result_type: Any) -> Callable[..., Any]:
        return self._method

    def __call__(self, *args: Any) -> Any:
        return self._method(*args)


class _Cursor:
    """A position in a vector or matrix, which ``(begin, last)`` builds another container from:
    the range form ``std::vector<T>(a.begin(), a.end())`` compares its two cursors and steps
    one, so this is what both an equal comparison and ``next()`` mean here. Two cursors are
    equal at one position over the same values, which is what a range over a symmetric matrix
    asks of the two lists a triangle is read out into."""

    def __init__(self, values: list[Any], at: int = 0) -> None:
        self._values, self._at = values, at

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, _Cursor)
            and self._at == other._at
            and self._values == other._values
        )

    def __iadd__(self, step: int) -> _Cursor:
        """``++it``: the next position, which walking a range moves to."""
        self._at += step
        return self

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__: Any = None  # a position, compared as one

    def __next__(self) -> Any:
        taken = self._values[self._at]
        self._at += 1
        return taken

    def __deref__(self) -> Any:
        """``*it``: the element the cursor is at, which a range reads at each step."""
        return self._values[self._at]

    def __iter__(self) -> Iterator[Any]:
        while self._at < len(self._values):
            yield next(self)


class _Shape:
    """``MatRepStd<T, D1, D2>`` and ``MatRepSym<T, D>``: the shape, and the numbers they store.

    ROOT's ``MatRepStd`` holds every element in one array and ``MatRepSym`` holds the upper
    triangle, so the two differ in how an index pair becomes an offset - which is what
    :meth:`__call__` and the ``off`` family of members answer here.
    """

    _kind = "std"

    def __init__(self, rows: int, cols: int, values: Any = None) -> None:
        self.rows, self.cols = rows, cols
        stored = rows * cols if self._kind == "std" else _triangle_size(rows)
        self._values = [0.0] * stored if values is None else [float(v) for v in values]
        if len(self._values) != stored:
            raise TypeError(f"a {self._kind} representation of {rows} by {cols} stores "
                            f"{stored} numbers, not {len(self._values)}")

    #: How many numbers the representation stores: ``kSize`` in ROOT.
    @property
    def kSize(self) -> int:
        return len(self._values)

    @property
    def kRows(self) -> int:
        return self.rows

    @property
    def kCols(self) -> int:
        return self.cols

    def _offset(self, row: int, column: int) -> int:
        if self._kind == "std":
            return row * self.cols + column
        return MatRepSym.off2(row, column)

    def __call__(self, row: int, column: int) -> float:
        """``operator()(i, j)``: one element, through the representation's own offset."""
        if not (0 <= row < self.rows and 0 <= column < self.cols):
            raise IndexError(f"({row}, {column}) is outside a {self.rows} by {self.cols} matrix")
        return self._values[self._offset(row, column)]

    def __setitem__(self, index: int, value: Any) -> None:
        self._values[int(index)] = float(value)

    @classmethod
    def __class_getitem__(cls, spec: Any) -> _Shape:
        _, *dims = spec if isinstance(spec, tuple) else (None, spec)
        return cls(int(dims[0]), int(dims[-1]))

    def __getitem__(self, index: int) -> float:
        """``operator[](i)``: the i-th stored number - a diagonal one, for a symmetric shape."""
        at = int(index) if self._kind == "std" else MatRepSym.off0(int(index))
        return self._values[at]

    def apply(self, index: int) -> float:
        """``apply(i)``: the i-th stored number, as ROOT's metafunctions read one."""
        return self[index]

    def Array(self) -> list[float]:
        """``Array()``: the stored numbers, in the order the representation keeps them."""
        return list(self._values)

    def _assign(self, other: Any) -> Any:
        self._values = list(other.Array() if isinstance(other, _Shape) else other._values)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __iadd__(self, other: Any) -> Any:
        self._values = [a + b for a, b in zip(self._values, other._values, strict=False)]
        return self

    def __isub__(self, other: Any) -> Any:
        self._values = [a - b for a, b in zip(self._values, other._values, strict=False)]
        return self

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Shape) and (self.rows, self.cols, self._values) == (
            other.rows, other.cols, other._values)

    def __ne__(self, other: object) -> bool:
        return not self == other

    #: A representation is a container of numbers, so it compares by them; its hash is its
    #: identity, because the numbers it holds change - and a shape is looked up in a cache.
    __hash__ = object.__hash__

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.rows}, {self.cols})"


class MatRepStd(_Shape):
    """``MatRepStd<T, D1, D2>``: a matrix that stores every element."""


class MatRepSym(_Shape):
    """``MatRepSym<T, D>``: a matrix that stores one triangle and mirrors the other."""

    _kind = "sym"

    @staticmethod
    def off0(index: int) -> int:
        """``off0(i)``: where the row ``i`` starts in the triangle, ``i(i+1)/2``."""
        return index * (index + 1) // 2

    @staticmethod
    def off2(row: int, column: int) -> int:
        """``off2(i, j)``: the offset of an element, whichever triangle it is in."""
        return MatRepSym.off0(row) + column if column < row else MatRepSym.off0(column) + row

    def off1(self, index: int) -> int:
        """``off1(k)``: the offset of the k-th element of the square, counting row-major."""
        return MatRepSym.off2(index // self.cols, index % self.cols)

    def off(self, index: int) -> int:
        """``off(i)``: the offset of row ``i``'s diagonal element, ``i(i+1)/2``."""
        return MatRepSym.off0(index)

    @staticmethod
    def offset(row: int, column: int) -> int:
        """``offset(i, j)``: the same offset ``operator()`` uses."""
        return MatRepSym.off2(row, column)


#: The representations a fourth template argument names, by the C++ name a macro writes.
_REPRESENTATIONS: dict[str, type[_Shape]] = {"MatRepSym": MatRepSym, "MatRepStd": MatRepStd}


def _declared_shape(dims: list[Any]) -> _Shape:
    """The shape a subscript's dimensions name: ``[3]`` ROOT's symmetric 3 by 3, ``[2, 3]``
    a full 2 by 3, and either followed by the ``MatRepSym``/``MatRepStd`` a macro's type gives
    as its fourth template argument."""
    sizes, representation = _dimensions_and_representation(dims)
    fitted = _representation(representation, sizes[0], sizes[-1])
    if fitted is not None:
        return fitted
    return MatRepSym(sizes[0], sizes[-1]) if len(sizes) == 1 else MatRepStd(sizes[0], sizes[-1])


def _dimensions_and_representation(dims: list[Any]) -> tuple[list[int], Any]:
    """ROOT's ``SMatrix<T, D1, D2, R>`` read off a subscript, whose dimensions come as numbers
    and whose representation comes as the C++ text of a type: ``'MatRepStd<double,2,3>'``."""
    sizes: list[int] = []
    named: list[Any] = []
    for each in dims:
        if _is_dimension(each):
            sizes.append(int(each))
        else:
            named.append(each)
    if not 1 <= len(sizes) <= 2 or len(named) > 1:
        raise TypeError(
            "an SMatrix is named by one or two dimensions and at most one MatRepSym or "
            f"MatRepStd, not {list(dims)!r}"
        )
    return sizes, named[0] if named else None


def _representation(named: Any, rows: int, cols: int) -> _Shape | None:
    """The ``MatRepSym``/``MatRepStd`` a fourth template argument names, or nothing when the
    type leaves it to ROOT's default; a symmetric one has to be square, as ROOT refuses to
    compile one that is not."""
    if named is None:
        return None
    fitted = named if isinstance(named, _Shape) else _named_representation(named, rows, cols)
    if fitted._kind == "sym" and fitted.rows != fitted.cols:
        raise TypeError(
            f"MatRepSym needs a square matrix, and {fitted.rows} by {fitted.cols} is not one"
        )
    return fitted


def _named_representation(text: Any, rows: int, cols: int) -> _Shape:
    """The representation the C++ text of a fourth template argument names, which is how a
    translated macro hands its type over - ``'MatRepSym<double,3>'`` - carrying the size it
    names, or else the shape the rest of the subscript already gave."""
    name, _, inside = str(text).partition("<")
    made = _REPRESENTATIONS.get(name.rpartition(":")[2].strip())
    if made is None:
        raise TypeError(
            "an SMatrix's fourth template argument is MatRepSym or MatRepStd, and "
            f"{text!r} is neither"
        )
    sizes = [int(part) for part in inside.partition(">")[0].split(",") if part.strip().isdigit()]
    return made(sizes[0], sizes[-1]) if sizes else made(rows, cols)


#: The classes subscripting has made so far, by ``(base name, element, dimensions)``.
_SHAPES: dict[tuple[Any, ...], type] = {}


def _vector(element: Any, size: int) -> Any:
    """The ``SVector`` class of that element type and size, made once."""
    return _shaped(SVector, element, (int(size),))


def _matrix(element: Any, rows: int, cols: int, symmetric: bool = False) -> Any:
    """The ``SMatrix`` class of that shape, made once."""
    return _shaped(SMatrix, element, (int(rows), int(cols), int(symmetric)))


def _shaped(base: Any, element: Any, dims: tuple[int, ...]) -> Any:
    """The subclass of ``base`` for this element type and shape, made once and reused so that
    ``isinstance`` works whatever a macro wrote the type out as each time."""
    key = (base.__name__, getattr(element, "__name__", element), dims)
    made: Any = _SHAPES.get(key)
    if made is None:
        made = type(f"{base.__name__}_{'_'.join(str(d) for d in dims)}", (base,), {})
        element_type = float if element in (float, "float", "double") else int
        made._element = element_type
        made._dims = dims
        _SHAPES[key] = made
    return made


class SVector:
    """``SVector<T, D>``: a vector of ``D`` numbers, written ``SVector['float', 3]``."""

    _element: Callable[[Any], Any] = float
    _dims: tuple[int, ...] = (0,)

    def __class_getitem__(cls, spec: Any) -> Any:
        element, size = spec if isinstance(spec, tuple) else (float, spec)
        return _vector(element, int(size))

    def __init__(self, *values: Any) -> None:
        self._values = [self._element(v) for v in self._given(values)]

    @property
    def kSize(self) -> int:
        """How many elements the vector holds, as ROOT's ``SVector::kSize`` does."""
        return self._dims[0]

    def _given(self, values: tuple[Any, ...]) -> list[Any]:
        """The numbers a constructor was handed: none for a zero vector, one sequence to
        copy, or one number per element."""
        given = [0] * self.kSize if not values else _selected(values)
        if len(given) != self.kSize:
            raise TypeError(
                f"an SVector of {self.kSize} elements cannot be built from {len(given)} values"
            )
        return given

    def __len__(self) -> int:
        return self.kSize

    def __iter__(self) -> _typing.Iterator[Any]:
        return iter(self._values)

    def __getitem__(self, index: int) -> Any:
        return self._values[index]

    def __setitem__(self, index: int, value: Any) -> None:
        self._values[index] = self._element(value)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SVector) and list(self._values) == list(other._values)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__: Any = None  # mutable, as ROOT's vector is

    def _combined(self, other: Any, op: Callable[[Any, Any], Any]) -> Any:
        """``op`` element by element against another vector, or against a number."""
        if isinstance(other, SVector):
            if other._values and len(other._values) != self.kSize:
                raise TypeError(
                    f"SVector sizes differ: {self.kSize} and {other.kSize}, so they cannot be "
                    "combined element by element"
                )
            paired = zip(self._values, other._values, strict=False)
            return type(self)(*[op(a, b) for a, b in paired])
        return type(self)(*[op(a, other) for a in self._values])

    def __add__(self, other: Any) -> Any:
        return self._combined(other, lambda a, b: a + b)

    __radd__ = __add__

    def __sub__(self, other: Any) -> Any:
        return self._combined(other, lambda a, b: a - b)

    def __rsub__(self, other: Any) -> Any:
        return self._combined(other, lambda a, b: b - a)

    def __mul__(self, other: Any) -> Any:
        return self._combined(other, lambda a, b: a * b)

    __rmul__ = __mul__

    def __truediv__(self, other: Any) -> Any:
        return self._combined(other, lambda a, b: a / b)

    def __neg__(self) -> Any:
        return type(self)(*[-a for a in self._values])

    def Place_at(self, vector: SVector, at: int) -> None:
        """Write ``vector`` into this one starting at index ``at``, as ``SVector::Place_at``
        does for a window of a longer vector."""
        for offset, value in enumerate(vector):
            self._values[at + offset] = self._element(value)

    def begin(self) -> _Cursor:
        """A cursor at the first element, so that ``std::vector<T>(v.begin(), v.end())`` - and
        every other range a macro builds from a vector - can read it."""
        return _Cursor(self._values)

    def end(self) -> _Cursor:
        """A cursor past the last element, which is where a range ends."""
        return _Cursor(self._values, self.kSize)

    def Dot(self, other: SVector) -> Any:
        """The scalar product with another vector of the same size."""
        return Dot(self, other)

    def Dim(self) -> int:
        """``Dim()``: how many elements the vector holds, which is its size at compile time."""
        return self.kSize

    def At(self, index: int) -> Any:
        """``At(i)``: one element, without the bounds check a ``[]`` read would make in C++."""
        return self._values[int(index)]

    def Array(self) -> list[Any]:
        """``Array()``: the elements themselves, in order."""
        return list(self._values)

    def apply(self, index: int) -> Any:
        """``apply(i)``: the i-th element, as ROOT's metafunctions read one."""
        return self._values[int(index)]

    def IsInUse(self, where: Any) -> bool:
        """``IsInUse(p)``: whether a pointer ROOT would be given points into this vector.

        There are no pointers here, so ``where`` is the index ``Array()`` would have been
        taken at: ``v.IsInUse(2)`` of a three-vector is true and ``v.IsInUse(3)`` is not.
        """
        return isinstance(where, int) and 0 <= where < self.kSize

    def Print(self) -> str:
        """``Print()``: the vector as ``operator<<`` writes it, which is what ROOT's returns."""
        return str(self)

    def Unit(self) -> Any:
        """``Unit()``: this vector at unit length, or itself when it has no length."""
        length = math.sqrt(float(self.Mag2()))
        return self / length if length else type(self)(*self._values)

    def _assign(self, other: SVector) -> Any:
        self._values = list(other._values)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __iadd__(self, other: Any) -> Any:
        self._values = list(self.__add__(other)._values)
        return self

    def __isub__(self, other: Any) -> Any:
        self._values = list(self.__sub__(other)._values)
        return self

    def __imul__(self, other: Any) -> Any:
        self._values = list(self.__mul__(other)._values)
        return self

    def __itruediv__(self, other: Any) -> Any:
        self._values = list(self.__truediv__(other)._values)
        return self

    def Mag2(self) -> Any:
        """The squared length, which ROOT keeps in the element type."""
        return self.Dot(self)

    def __str__(self) -> str:
        return ", ".join(_text(v) for v in self._values)


def Dot(one: SVector, two: SVector) -> Any:
    """``Dot(a, b)``: the scalar product, in the element type of ``one``.

    A macro calls ``Dot`` unqualified, and C++ finds it by its arguments' namespace:
    ``ROOT::Math::Dot`` of two ``SVector``s, ``ROOT::VecOps::Dot`` of two ``RVec``s
    (math/vecops/vo002_VectorCalculations.C). ``ROOT.Dot`` is this one, so it is this
    one that hands anything but an ``SVector`` on to ``VecOps``.
    """
    if not isinstance(one, SVector):
        from ..rdf.rvec import VecOps

        return VecOps.Dot(one, two)
    if len(one._values) != len(two._values):
        raise TypeError(
            f"a scalar product needs vectors of one size, not {one.kSize} and {two.kSize}"
        )
    total = sum(a * b for a, b in zip(one._values, two._values, strict=True))
    return one._element(total)


class SMatrix:
    """``SMatrix<T, D1, D2, R>``: ``D1`` by ``D2`` numbers, written ``SMatrix['float', 4, 3]``;
    one dimension gives ROOT's symmetric matrix."""

    _element: Callable[[Any], Any] = float
    _dims: tuple[int, ...] = (0, 0)

    def __class_getitem__(cls, spec: Any) -> Any:
        if not isinstance(spec, tuple):
            raise TypeError(f"SMatrix needs an element type and its dimensions, not {spec!r}")
        element, *dims = spec
        shape = _declared_shape(dims)
        return _matrix(element, shape.rows, shape.cols, shape._kind == "sym")

    def __init__(self, *values: Any) -> None:
        self._values = [0] * (self.kRows * self.kCols)
        if values:
            self._filled(_selected(values))

    def _filled(self, given: list[Any]) -> None:
        """Fill from the elements in row order, and from the upper triangle when the matrix is
        symmetric, which is all ``MatRepSym`` stores and so all its iterators hand over."""
        if self._symmetric:
            self._filled_triangle(given)
            return
        if len(given) != len(self._values):
            raise TypeError(
                f"an SMatrix of {self.kRows} by {self.kCols} cannot be built from "
                f"{len(given)} values"
            )
        for index, value in enumerate(given):
            self._values[index] = self._element(value)

    def _filled_triangle(self, given: list[Any]) -> None:
        """A symmetric matrix from its upper triangle taken column by column, which is the
        order ``SMatrix<T,N>(v.begin(), v.end())`` copies - ROOT's ``MatRepSym`` keeps that
        triangle and mirrors the other one. Anything past the triangle is not read, as ROOT
        does not read it either."""
        stored = _triangle_size(self.kRows)
        if len(given) < stored:
            raise TypeError(
                f"a symmetric SMatrix of {self.kRows} by {self.kCols} is built from the "
                f"{stored} values of its upper triangle, and {len(given)} is not that many"
            )
        at = 0
        for col in range(self.kCols):
            for row in range(col + 1):
                self[row, col] = given[at]
                at += 1

    @property
    def _symmetric(self) -> bool:
        return bool(self._dims[2])

    @property
    def kRows(self) -> int:
        """How many rows the matrix has, as ROOT's ``SMatrix::kRows`` does."""
        return self._dims[0]

    @property
    def kCols(self) -> int:
        """How many columns the matrix has, as ROOT's ``SMatrix::kCols`` does."""
        return self._dims[1]

    @property
    def kSize(self) -> int:
        """How many elements are stored: all of them, or one triangle of a symmetric one."""
        return self.kRows * self.kCols

    def __call__(self, row: int, col: int) -> Any:
        return self._values[row * self.kCols + col]

    def At(self, row: int, col: int = -1) -> Any:
        """``At(i, j)``: one element, and ``At(k)``: the k-th stored number."""
        if col < 0:
            return self._values[int(row)]
        return self(*((row, col) if isinstance(row, int) else row))

    def Array(self) -> list[Any]:
        """``Array()``: every element, row by row, as ROOT's storage holds them."""
        return list(self._values)

    def apply(self, index: int) -> Any:
        """``apply(k)``: the k-th stored number, as ROOT's metafunctions read one."""
        return self._values[int(index)]

    def IsInUse(self, where: Any) -> bool:
        """``IsInUse(p)``: whether a pointer ROOT would be given points into this matrix - here,
        whether the index ``Array()`` would have been taken at is one of its own."""
        return isinstance(where, int) and 0 <= where < len(self._values)

    def Print(self) -> str:
        """``Print()``: the matrix as ``operator<<`` writes it."""
        return str(self)

    def Det(self) -> Any:
        """``Det()``: the determinant, ROOT's own spelling."""
        return self.Determinant()

    def Det2(self) -> Any:
        """``Det2()``: the determinant for a matrix small enough for ROOT's closed form, which is
        the same number as :meth:`Det`."""
        return self.Determinant()

    def InvertChol(self) -> bool:
        """``InvertChol()``: invert a symmetric positive-definite matrix by Cholesky, in place."""
        inverse = self._cholesky_inverse()
        if inverse is None:
            return False
        self._values = list(inverse)
        return True

    def InverseChol(self, ifail: Any = None) -> SMatrix:
        """``InverseChol(ifail)``: :meth:`Inverse`'s contract by Cholesky, which needs a
        symmetric positive-definite matrix - ``ifail`` 1 and this matrix back for any other.

        ROOT's own ``InverseChol`` writes its answer into ``ifail`` through a reference, so a
        caller that never reads it still holds a matrix rather than nothing.
        """
        return self._inverse(ifail, "InvertChol")

    def _cholesky_inverse(self) -> list[Any] | None:
        """The inverse of a symmetric matrix by Cholesky, or ``None`` when it is not definite.

        ``L L^T``'s inverse is ``L^-T L^-1``: the two factors are the rows of the inverse
        multiplied the other way round, which the off-diagonal elements tell apart.
        """
        if self.kRows != self.kCols or not self._symmetric:
            return None
        try:
            lower = np.linalg.cholesky(self._array())
        except np.linalg.LinAlgError:
            return None
        inverse = np.linalg.inv(lower).T @ np.linalg.inv(lower)
        return [self._element(value) for value in inverse.ravel().tolist()]

    def _assign(self, other: Any) -> Any:
        self._values = list(other._values)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __iadd__(self, other: Any) -> Any:
        self._values = list(self.__add__(other)._values)
        return self

    def __isub__(self, other: Any) -> Any:
        self._values = list(self.__sub__(other)._values)
        return self

    def __imul__(self, other: Any) -> Any:
        """``operator*=``: the product, in place - by a number, a vector or a matrix."""
        self._values = list(self.__mul__(other)._values)
        return self

    def __itruediv__(self, other: Any) -> Any:
        self._values = list(self.__truediv__(other)._values)
        return self

    def __setcall__(self, row: int, col: int, value: Any) -> None:
        """``m(i, j) = value``, which the translator hands over rather than indexing."""
        self.__setitem__((row, col), value)

    def __getitem__(self, cell: tuple[int, int]) -> Any:
        return self(*cell)

    def __setitem__(self, cell: tuple[int, int], value: Any) -> None:
        row, col = cell
        self._values[row * self.kCols + col] = self._element(value)
        if self._symmetric:
            self._values[col * self.kCols + row] = self._element(value)

    def _array(self) -> Any:
        return np.array(self._values, dtype=float).reshape(self.kRows, self.kCols)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SMatrix) and list(self._values) == list(other._values)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__: Any = None  # mutable, as ROOT's matrix is

    def _same_shape(self, other: SMatrix) -> None:
        if (other.kRows, other.kCols) != (self.kRows, self.kCols):
            raise TypeError(
                "SMatrix shapes differ: "
                f"{self.kRows} by {self.kCols} and {other.kRows} by {other.kCols}, so they "
                "cannot be combined element by element"
            )

    def __add__(self, other: Any) -> Any:
        if isinstance(other, SMatrix):
            self._same_shape(other)
            return type(self)([a + b for a, b in zip(self._values, other._values, strict=False)])
        return type(self)([a + other for a in self._values])

    def __sub__(self, other: Any) -> Any:
        if isinstance(other, SMatrix):
            self._same_shape(other)
            return type(self)([a - b for a, b in zip(self._values, other._values, strict=False)])
        return type(self)([a - other for a in self._values])

    def __mul__(self, other: Any) -> Any:
        if isinstance(other, SVector):
            return self._times_vector(other)
        if isinstance(other, SMatrix):
            return self._times_matrix(other)
        made = type(self)([a * other for a in self._values])
        return made

    def __rmul__(self, other: Any) -> Any:
        return self * other

    def __truediv__(self, other: Any) -> Any:
        return type(self)([a / other for a in self._values])

    def __neg__(self) -> Any:
        return type(self)([-a for a in self._values])

    def _times_matrix(self, other: SMatrix) -> Any:
        """The matrix product, which exists once the shapes meet: (n by m) by (m by p)."""
        if self.kCols != other.kRows:
            raise TypeError(
                f"cannot multiply a {self.kRows} by {self.kCols} matrix by a "
                f"{other.kRows} by {other.kCols} one: the inner dimensions differ"
            )
        product = self._array() @ other._array()
        made = _matrix(type(self)._element, self.kRows, other.kCols)
        return made(product.ravel().tolist())

    def _times_vector(self, other: SVector) -> SVector:
        """The matrix applied to a vector, which needs as many elements as there are columns."""
        if self.kCols != other.kSize:
            raise TypeError(
                f"cannot apply a {self.kRows} by {self.kCols} matrix to a vector of "
                f"{other.kSize} elements: the dimensions differ"
            )
        applied = self._array() @ np.array(list(other), dtype=float)
        wide = _vector(type(other)._element, self.kRows)
        return _typing.cast(SVector, wide(*applied.tolist()))

    def Transpose(self) -> Any:
        """The transpose, of the mirrored shape."""
        transposed = self._array().T
        made = _matrix(float, self.kCols, self.kRows)(transposed.ravel().tolist())
        return _typing.cast(SMatrix, made)

    def Trace(self) -> Any:
        """The sum of the diagonal, in the element type."""
        diagonal = [self._values[i * self.kCols + i] for i in range(min(self.kRows, self.kCols))]
        return self._element(sum(diagonal))

    def Determinant(self) -> Any:
        """The determinant of a square matrix, which a symmetric one always is."""
        if self.kRows != self.kCols:
            raise TypeError(
                f"only a square matrix has a determinant, and this one is {self.kRows} by "
                f"{self.kCols}"
            )
        return self._element(np.linalg.det(self._array()))

    def Invert(self) -> bool:
        """Replace a square matrix by its inverse in place, as ROOT's ``Invert`` does, and say
        whether it could: a singular matrix is left as it was and ``False`` comes back."""
        if self.kRows != self.kCols:
            return False
        try:
            inverse = np.linalg.inv(self._array())
        except np.linalg.LinAlgError:
            return False
        self._values = [self._element(v) for v in inverse.ravel().tolist()]
        return True

    def InvertFast(self) -> bool:
        """ROOT's ``InvertFast``: Cramer's rule, which finds the inverse this kit's factorization
        does - ROOT documents the fast one as the *less* accurate of the two, not as a different
        answer, so the two calls are one here."""
        return self.Invert()

    def Inverse(self, ifail: Any = None) -> SMatrix:
        """``Inverse(ifail)``: a matrix that is the inverse, and ``ifail`` says whether it worked.

        ROOT's contract, from ``Math/SMatrix.h``: "in case the inversion fails the current matrix
        is returned", and "ifail will be set to 0 when inversion is successful" - so a singular
        matrix comes back unchanged with ``ifail`` 1, and a caller that never reads ``ifail``
        still holds a matrix rather than nothing.
        """
        return self._inverse(ifail, "Invert")

    def InverseFast(self, ifail: Any = None) -> SMatrix:
        """``InverseFast(ifail)``: the same contract as :meth:`Inverse`, by the fast rule."""
        return self._inverse(ifail, "InvertFast")

    def _inverse(self, ifail: Any, invert: str) -> SMatrix:
        """The inverse by the rule ROOT names, ``ifail`` set to 0 when it worked and 1 when
        it did not - and then this matrix as it was, as ``Math/SMatrix.h`` promises."""
        made = self._copy()
        worked = bool(getattr(made, invert)())
        store(ifail, 0 if worked else 1)
        return made if worked else self._copy()

    def _copy(self) -> SMatrix:
        """A matrix of the same shape and values - what ``Inverse`` hands back, since ROOT's
        returns a new one and leaves the matrix it was called on as it was."""
        made: SMatrix = _matrix(self._element, self.kRows, self.kCols, self._symmetric)()
        made._values = list(self._values)
        return made

    def Place_in_row(self, vector: SVector, row: int, col: int) -> None:
        """Write ``vector`` into the row starting at ``(row, col)``."""
        for offset, value in enumerate(vector):
            self[row, col + offset] = value

    def Place_in_col(self, vector: SVector, row: int, col: int) -> None:
        """Write ``vector`` into the column starting at ``(row, col)``."""
        for offset, value in enumerate(vector):
            self[row + offset, col] = value

    def Place_at(self, other: SMatrix, row: int, col: int) -> None:
        """Write ``other`` into this matrix with its top left corner at ``(row, col)``."""
        for i in range(other.kRows):
            for j in range(other.kCols):
                self[row + i, col + j] = other(i, j)

    def Row(self, row: int) -> SVector:
        """One row as a vector, as ``SMatrix::Row`` makes it."""
        return self._vector_of([self._values[row * self.kCols + c] for c in range(self.kCols)])

    def Col(self, col: int) -> SVector:
        """One column as a vector, as ``SMatrix::Col`` makes it."""
        return self._vector_of([self._values[r * self.kCols + col] for r in range(self.kRows)])

    def Diagonal(self) -> SVector:
        """The diagonal as a vector, which is as long as the shorter side."""
        return self._vector_of(
            [self._values[i * self.kCols + i] for i in range(min(self.kRows, self.kCols))]
        )

    def _vector_of(self, numbers: list[Any]) -> SVector:
        """A vector of this matrix's element type holding ``numbers``."""
        made = _vector(type(self)._element, len(numbers))
        return _typing.cast(SVector, made(numbers))

    @_Templated
    def SubRow(self, row: int, col: int) -> SVector:
        """The rest of row ``row`` from column ``col``, as ``SubRow<M>(row, col)`` copies."""
        return self._vector_of(
            [self._values[row * self.kCols + c] for c in range(col, self.kCols)]
        )

    @_Templated
    def SubCol(self, row: int, col: int) -> SVector:
        """The rest of column ``col`` from row ``row``, as ``SubCol<M>(row, col)`` copies."""
        return self._vector_of(
            [self._values[r * self.kCols + col] for r in range(row, self.kRows)]
        )

    @_Templated
    def Sub(self, row: int, col: int) -> SMatrix:
        """The corner from ``(row, col)`` to the bottom right, as ``Sub<M>(row, col)`` copies:
        the shape a macro names in the angle brackets is the remainder, which the translator
        does not pass on."""
        made = _matrix(type(self)._element, self.kRows - row, self.kCols - col)
        cells = [self(r, c) for r in range(row, self.kRows) for c in range(col, self.kCols)]
        return _typing.cast(SMatrix, made(cells))

    def UpperBlock(self) -> SVector:
        """The upper triangle in row order, which is what a symmetric matrix stores."""
        cells = [
            self._values[r * self.kCols + c]
            for r in range(self.kRows)
            for c in range(r, self.kCols)
        ]
        return self._vector_of(cells)

    def LowerBlock(self) -> SVector:
        """The lower triangle in row order, the same numbers as the upper one when the matrix
        is symmetric."""
        cells = [
            self._values[r * self.kCols + c] for r in range(self.kRows) for c in range(r + 1)
        ]
        return self._vector_of(cells)

    def _stored_values(self) -> list[Any]:
        """What a range over this matrix hands over: every element in row order, or one
        triangle of a symmetric one, which is all it keeps."""
        if not self._symmetric:
            return self._values
        return [self(row, col) for col in range(self.kCols) for row in range(col + 1)]

    class SMatrixRow:
        """``SMatrix::SMatrixRow``: one writable row, as ``m[i]`` hands it over."""

        def __init__(self, matrix: Any, row: int) -> None:
            self._matrix, self._row = matrix, int(row)

        def __getitem__(self, column: int) -> Any:
            return self._matrix(self._row, column)

        def __setitem__(self, column: int, value: Any) -> None:
            self._matrix[self._row, column] = value

        def _assign(self, other: Any) -> Any:
            for column, value in enumerate(other):
                self[column] = value
            return self

        def _destruct(self) -> None:
            """ROOT's destructor, which has nothing to free here."""

    class SMatrixRow_const:
        """``SMatrix::SMatrixRow_const``: one row to read, as a constant ``m[i]`` hands it over."""

        def __init__(self, matrix: Any, row: int) -> None:
            self._matrix, self._row = matrix, int(row)

        def __getitem__(self, column: int) -> Any:
            return self._matrix(self._row, column)

        def _assign(self, other: Any) -> Any:
            return self

        def _destruct(self) -> None:
            """ROOT's destructor, which has nothing to free here."""

    def begin(self) -> _Cursor:
        """A cursor at the first stored element, so a range built from
        ``(m.begin(), m.end())`` reads the matrix as ROOT's iterators hand it over."""
        return _Cursor(self._stored_values())

    def end(self) -> _Cursor:
        """A cursor past the last stored element."""
        return _Cursor(self._stored_values(), len(self._stored_values()))

    def _product_by_element(self, other: Any) -> Any:
        """Each element times the matching one, or times a number: ``Times(a, b)``, which is
        not the matrix product ``a * b`` is."""
        if isinstance(other, SMatrix):
            self._same_shape(other)
            return type(self)([a * b for a, b in zip(self._values, other._values, strict=True)])
        return type(self)([a * other for a in self._values])

    def __iter__(self) -> _typing.Iterator[Any]:
        return iter(self._values)

    def __str__(self) -> str:
        """ROOT's ``operator<<``: ``[ `` then each element right aligned in twelve columns, one
        row a line, and `` ]`` after the last."""
        rows = [
            "".join(f"{_text(self._values[r * self.kCols + c]):>12}" for c in range(self.kCols))
            for r in range(self.kRows)
        ]
        return "[ " + "\n  ".join(rows) + " ]"


class AssignSym:
    """``AssignSym::Evaluate(sym, product)``: a symmetric matrix given the one triangle a
    product ROOT knows is symmetric - what ``Similarity`` returns and a Kalman fit writes as
    ``H*Cp*Transpose(H)``, which is only symmetric up to rounding, so ROOT fills the triangle
    it stores and mirrors it rather than checking the other half."""

    @staticmethod
    def Evaluate(lhs: Any, rhs: Any) -> None:
        """Write ``rhs``'s lower triangle into ``lhs``, which is the triangle ROOT's
        ``MatRepSym`` keeps, and mirror it - the rest of ``rhs`` is not looked at."""
        if not isinstance(lhs, SMatrix) or not lhs._symmetric:
            raise TypeError(
                "AssignSym::Evaluate takes a symmetric SMatrix, SMatrix<T,N,MatRepSym<T,N>> "
                "or SMatrix<T,N> of one dimension, as its result; pass a matrix of that shape "
                "or assign element by element"
            )
        for row in range(lhs.kRows):
            for col in range(row + 1):
                lhs[row, col] = rhs[row, col]

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

def Transpose(matrix: SMatrix) -> SMatrix:
    """``Transpose(A)``: the mirrored matrix, which is what ``A.Transpose()`` makes too."""
    return _typing.cast(SMatrix, matrix.Transpose())


def Mag2(vector: SVector) -> Any:
    """``Mag2(x)``: the squared length, ``Dot(x, x)``, kept in the element type."""
    return Dot(vector, vector)


def Mag(vector: SVector) -> Any:
    """``Mag(x)``: the length, in the element type - which ROOT truncates for an integer one."""
    return vector._element(math.sqrt(Dot(vector, vector)))


def Unit(vector: SVector) -> SVector:
    """``Unit(x)``: the same direction, one long, as ``x / Mag(x)``."""
    return _typing.cast(SVector, vector / Mag(vector))


def Cross(one: SVector, other: SVector) -> SVector:
    """``Cross(a, b)``: the vector product of two three-element vectors."""
    if one.kSize != 3 or other.kSize != 3:
        raise TypeError(
            f"a vector product is of two vectors of three elements, not {one.kSize} and "
            f"{other.kSize}"
        )
    a, b = list(one), list(other)
    return type(one)(
        a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]
    )


def Times(one: Any, two: Any) -> Any:
    """``Times(a, b)``: the element-by-element product - of two matrices, of a matrix and a
    number, or of two vectors - which ROOT keeps apart from the matrix product."""
    if isinstance(one, SMatrix):
        return one._product_by_element(two)
    return one._combined(two, lambda a, b: a * b)


def Square(one: Any) -> Any:
    """``Square(x)``: each element multiplied by itself, which is ``Times(x, x)``."""
    return Times(one, one)


def Similarity(one: Any, other: Any) -> Any:
    """``Similarity(x, A)``: ``x^T A x`` for a vector and a matrix, and ``A B A^T`` for two
    matrices, which is the sandwich a Kalman fit is written with."""
    if isinstance(one, SVector):
        return Dot(one, other * one)
    return one * other * one.Transpose()


def SimilarityT(one: Any, other: Any) -> Any:
    """``SimilarityT(A, B)``: ``A^T B A``, the same sandwich with the first matrix transposed
    on the other side."""
    return one.Transpose() * other * one


def SMatrixIdentity(like: Any = None) -> Any:
    """``SMatrixIdentity<T,D1,D2>()``: the identity matrix of the shape the declaration it is
    assigned to names, which is where C++ reads the template arguments from - ``like`` is that
    declared class, and without it the shape is not written anywhere in the call."""
    if like is None:
        raise TypeError(
            "SMatrixIdentity() takes its shape from the variable it initialises, and the "
            "translator has to name that variable's class here for the identity to have a size"
        )
    identity = like()
    for at in range(min(identity.kRows, identity.kCols)):
        identity[at, at] = 1
    return identity


# ROOT's ``SMatrixIdentity`` and ``AssignSym`` are tag classes; here the first is the helper
# above, so it answers the two members a tag has - an assignment and a destructor - as no-ops.
for _member in ("_assign", "_destruct"):
    setattr(SMatrixIdentity, _member, lambda self, other=None: None)


class SMatrixNoInit:
    """``SMatrixNoInit``: the tag that builds an ``SMatrix`` without initialising its storage."""

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class RowOffsets:
    """``RowOffsets<D>``: where each element of a symmetric ``D`` by ``D`` square is stored.

    ROOT's ``MatRepSym`` answers an element's offset by a table built at compile time; this
    is that table, and ``RowOffsets<4>(1, 2)`` gives the index ``MatRepSym`` would use.
    """

    _size = 2

    def __class_getitem__(cls, size: Any) -> Any:
        return _row_offsets(int(size))

    def __init__(self) -> None:
        self._offsets = [MatRepSym.off2(index // self._size, index % self._size)
                         for index in range(self._size * self._size)]

    def __call__(self, row: int, column: int) -> int:
        """``operator()(i, j)``: the offset of that element."""
        return self._offsets[row * self._size + column]

    def apply(self, index: int) -> int:
        """``apply(k)``: the offset the k-th row-major element has."""
        return self._offsets[index]

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


#: The ``RowOffsets<D>`` classes made so far, by their size.
_OFFSETS: dict[int, type] = {}


def _row_offsets(size: int) -> type:
    """The ``RowOffsets<D>`` class of that size, made once."""
    made = _OFFSETS.get(size)
    if made is None:
        made = type(f"RowOffsets_{size}", (RowOffsets,), {"_size": size})
        _OFFSETS[size] = made
    return made


class Inverter:
    """``Inverter<N>``: ROOT's general fixed-size inverse, by Gauss-Jordan elimination."""

    _size = 0

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __class_getitem__(cls, size: Any) -> Any:
        return _shaped_size(Inverter, int(size))

    @classmethod
    def Invert(cls, matrix: Any, target: Any = None) -> Any:
        """``Invert(m)``/``Invert(m, im)``: the inverse, or ``None`` when the matrix is singular."""
        values = _square_values(matrix)
        inverse = _gauss_jordan(values)
        if inverse is None:
            return None
        made = _square_matrix(inverse)
        if target is None:
            return made
        for row, values_row in enumerate(inverse):
            for column, value in enumerate(values_row):
                target[row, column] = value
        return True


class FastInverter(Inverter):
    """``FastInverter<N>``: the inverse ROOT computes for a small matrix in closed form."""

    def __class_getitem__(cls, size: Any) -> Any:
        return _shaped_size(FastInverter, int(size))


#: The fixed-size inverter classes made so far, by name and size.
_SIZED: dict[tuple[str, int], type] = {}


def _shaped_size(base: Any, size: int) -> type:
    """The ``Inverter<N>``/``FastInverter<N>`` class of that size, made once."""
    key = (base.__name__, size)
    made = _SIZED.get(key)
    if made is None:
        made = type(f"{base.__name__}_{size}", (base,), {"_size": size})
        _SIZED[key] = made
    return made


def _square_values(matrix: Any) -> list[list[float]]:
    """A matrix as a list of rows of numbers, however it was given."""
    rows = getattr(matrix, "kRows", None) or getattr(matrix, "rows", None)
    if rows is None:
        return [[float(value) for value in row] for row in matrix]
    return [[float(matrix[row, column]) for column in range(matrix.kCols)] for row in range(rows)]


def _square_matrix(values: list[list[float]]) -> Any:
    """An ``SMatrix`` of the given numbers, of the size they make."""
    size = len(values)
    made = _matrix(float, size, size)()
    for row, row_values in enumerate(values):
        for column, value in enumerate(row_values):
            made[row, column] = value
    return made


def _gauss_jordan(values: list[list[float]]) -> list[list[float]] | None:
    """The inverse of a square matrix by Gauss-Jordan elimination, or ``None`` if singular."""
    size = len(values)
    work = [list(map(float, row)) + [float(i == j) for j in range(size)]
            for i, row in enumerate(values)]  # fmt: skip
    for column in range(size):
        if not _pivot(work, column):
            return None
        _eliminate(work, column)
    return [row[size:] for row in work]


def _pivot(work: list[list[float]], column: int) -> bool:
    """Swap the largest remaining pivot into place, or say the matrix is singular."""
    best = max(range(column, len(work)), key=lambda row: abs(work[row][column]))
    if abs(work[best][column]) < 1e-300:
        return False
    work[column], work[best] = work[best], work[column]
    return True


def _eliminate(work: list[list[float]], column: int) -> None:
    """Scale the pivot row to one and clear its column in every other row."""
    work[column] = [value / work[column][column] for value in work[column]]
    for row in range(len(work)):
        factor = work[row][column]
        if row != column and factor:
            work[row] = [a - factor * b for a, b in zip(work[row], work[column], strict=False)]


class _MetaDot:
    """The compile-time dot products ROOT's expression templates recurse through."""

    def __class_getitem__(cls, depth: Any) -> Any:
        """``meta_dot<N>`` is this class: how deep ROOT unfolded it changes no answer here."""
        return cls

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    @staticmethod
    def f(one: Any, other: Any, offset: int = 0) -> float:
        """``f(a, b, offset)``: the sum of the products ROOT's metafunction unfolds to."""
        return float(sum(one.apply(offset + index) * other.apply(index)
                         for index in range(_stored(one))))


class meta_dot(_MetaDot):
    """``meta_dot<N>``: the whole dot product of two stored runs."""


class meta_mag(_MetaDot):
    """``meta_mag<N>``: the squared length a stored run has, its own dot product."""

    @staticmethod
    def f(one: Any, other: Any = None, offset: int = 0) -> float:
        return float(sum(one.apply(index) ** 2 for index in range(_stored(one))))


class meta_row_dot(_MetaDot):
    """``meta_row_dot<N>``: one row of a matrix times a vector."""

    @staticmethod
    def f(one: Any, other: Any, offset: int = 0) -> float:
        return float(sum(one.apply(offset + index) * other.apply(index)
                         for index in range(_stored(other))))


class meta_col_dot(_MetaDot):
    """``meta_col_dot<N>``: one column of a matrix times a vector."""

    @staticmethod
    def f(one: Any, other: Any, offset: int = 0) -> float:
        columns = getattr(one, "kCols", _stored(other))
        return float(sum(one.apply(columns * index + offset) * other.apply(index)
                         for index in range(_stored(other))))


class meta_matrix_dot(_MetaDot):
    """``meta_matrix_dot<N>``: one element of a matrix product, by its row-major offset."""

    @staticmethod
    def f(one: Any, other: Any, offset: int = 0) -> float:
        columns = getattr(other, "kCols", 1)
        return float(sum(
            one.apply(offset // columns * getattr(one, "kCols", columns) + index)
            * other.apply(columns * index + offset % columns)
            for index in range(columns)))


def _stored(value: Any) -> int:
    """How many numbers a stored run holds: a vector's size, or a shape's."""
    return int(getattr(value, "kSize", len(getattr(value, "_values", ()))))
