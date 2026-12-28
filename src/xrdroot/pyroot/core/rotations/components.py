"""What GenVector's rotations, boosts and motions share: numbers given and handed out in every
form ROOT's overloads take them, the text ``operator<<`` writes, and being copied and compared.
"""

from __future__ import annotations

import copy
import io
import numbers
from collections.abc import Callable
from typing import Any

from ....cppstd.cells import Cell
from ....cppstd.containers import _VectorIterator
from ....cppstd.streams import ostream
from ..genvector import DisplacementVector3D, _text, _Vector

__all__ = [
    "Held", "is_number", "moved_vector", "referred", "rows_written", "taken", "three_of", "written",
]  # fmt: skip


def is_number(value: Any) -> bool:
    """Is ``value`` one number, rather than somewhere numbers are?"""
    return isinstance(value, numbers.Number)


def taken(values: tuple[Any, ...], count: int, what: str) -> tuple[float, ...]:
    """The ``count`` numbers of ``SetComponents(a, b, ...)``, or of ``SetComponents(begin, end)``
    and ``SetComponents(begin)`` - a sequence, or an iterator or a pointer into one."""
    if len(values) == count and all(map(is_number, values)):
        return tuple(map(float, values))
    if len(values) in (1, 2) and not is_number(values[0]):
        return _read_from(values[0], count, what)
    raise TypeError(f"{what} takes {count} components, not {len(values)}")


def _read_from(begin: Any, count: int, what: str) -> tuple[float, ...]:
    """``count`` numbers from ``begin`` on."""
    place, start = _place(begin)
    if hasattr(place, "__len__") and len(place) < start + count:
        raise TypeError(f"{what} takes {count} components, not {len(place) - start}")
    return tuple(float(place[start + at]) for at in range(count))


def _place(begin: Any) -> tuple[Any, int]:
    """What ``begin`` points into and how far in: a container's iterator is a place in its
    container, and an array handed over by reference is the array."""
    if isinstance(begin, _VectorIterator):
        return begin._owner, begin._position
    return referred(begin), 0


def referred(given: Any) -> Any:
    """What a translated macro's reference is to: the variable's own object, unless that is a
    number, which is stored through the reference."""
    if isinstance(given, Cell) and not is_number(given.value):
        return given.value
    return given


def written(dest: tuple[Any, ...], values: tuple[float, ...]) -> Any:
    """``GetComponents(a, b, ...)`` into references, ``GetComponents(begin, end)`` and
    ``GetComponents(begin)`` into an array - and, asked with nothing, the numbers themselves."""
    if not dest:
        return values
    if _are_references(dest, len(values)):
        for cell, value in zip(dest, values, strict=True):
            cell.value = value
        return None
    place, start = _place(dest[0])
    if len(dest) > 2 or not hasattr(place, "__setitem__"):
        raise TypeError(f"the {len(values)} components are written to as many references, or "
                        "into an array that has room for them")  # fmt: skip
    for at, value in enumerate(values):
        place[start + at] = value
    return None


def _are_references(dest: tuple[Any, ...], count: int) -> bool:
    """Are these ``count`` references to a number each?"""
    return len(dest) == count and all(hasattr(referred(cell), "value") for cell in dest)


def three_of(v: Any) -> tuple[float, float, float]:
    """The x, y and z of a vector or a point, GenVector's or any other that says them."""
    if isinstance(v, _Vector):
        x, y, z = v._cartesian()[:3]
        return x, y, z
    if hasattr(v, "X"):
        return float(v.X()), float(v.Y()), float(v.Z())
    if hasattr(v, "x") and hasattr(v, "y") and hasattr(v, "z"):
        return float(v.x()), float(v.y()), float(v.z())
    raise TypeError(f"a {type(v).__name__} is not a vector: it has no x(), y() and z()")


def rows_written(stream: Any, values: tuple[Any, ...], width: int) -> None:
    """Numbers as ``operator<<`` lays a matrix out: each row begun by a new line."""
    for start in range(0, len(values), width):
        for at, value in enumerate(values[start : start + width]):
            stream << ("  " if at else "\n") << value
    stream << "\n"


class Held:
    """An object that is the numbers it holds: copied, compared and streamed as they are."""

    #: How many numbers ``SetComponents`` takes.
    COUNT = 0
    #: What a refusal calls it.
    WHAT = "this"

    def _numbers(self) -> tuple[float, ...]:
        raise NotImplementedError

    def _take(self, values: tuple[float, ...]) -> None:
        raise NotImplementedError

    def _become(self, other: Any) -> None:
        """``operator=``: to be the other, of the same class unless one converts."""
        if not isinstance(other, type(self)):
            raise TypeError(f"{self.WHAT} cannot be made of a {type(other).__name__}")
        self.__dict__.update(other.__dict__)

    def SetComponents(self, *values: Any) -> None:
        self._take(taken(values, self.COUNT, self.WHAT))

    def GetComponents(self, *dest: Any) -> Any:
        return written(dest, self._numbers())

    def Invert(self) -> None:
        raise NotImplementedError

    def Inverse(self) -> Any:
        """``Inverse()``: a copy of it, inverted."""
        made = copy.copy(self)
        made.Invert()
        return made

    def _assign(self, other: Any) -> Any:
        self._become(other)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __imul__(self, other: Any) -> Any:
        """``r *= s``: ``*this = (*this) * s``, the object staying the one it is."""
        self._become(self * other)
        return self

    def cxx_write(self, stream: Any) -> None:
        """``os << r``, number by number, so that the stream's own precision writes them."""
        rows_written(stream, self._numbers(), self.COUNT)

    def __str__(self) -> str:
        text = io.StringIO()
        self.cxx_write(ostream(text))
        return text.getvalue()

    def __repr__(self) -> str:
        return f"<ROOT.Math.{type(self).__name__} {_text(self._numbers())}>"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, type(self)) and self._numbers() == other._numbers()

    def __hash__(self) -> int:
        return hash(self._numbers())


def moved_vector(v: Any, move: Callable[[tuple[float, float, float]], Any]) -> Any:
    """``r(v)``: ``v`` with ``move`` done to its components, in its own class and its own
    coordinates; a four-vector keeps its energy."""
    if isinstance(v, _Vector):
        if not isinstance(v, DisplacementVector3D):
            if len(v._cartesian()) != 4:
                raise TypeError(f"a rotation of space does not turn a {type(v).__name__}")
            return v._made((*move(three_of(v)), v._cartesian()[3]))
        return v._made(move(three_of(v)))
    return type(v)(*move(three_of(v)))
