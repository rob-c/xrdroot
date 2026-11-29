"""``std::optional<T>`` and ``std::nullopt``: a value that may not be there.

C++17's optional is a *value* wrapper - ``std::optional<int> o = 5`` holds an int - so the
translation keeps it as the object :class:`optional` wraps, and every member answers the
element or whether there is one. ``*o`` is the element, as ``*p`` of a pointer is what it
points at, and ``o.value()`` throws ``std::bad_optional_access`` where there is none.
"""

from __future__ import annotations

from typing import Any

from .objects import CppOutOfRange

__all__ = ["optional", "nullopt", "nullopt_t", "make_optional"]


class nullopt_t:
    """``std::nullopt``: the empty optional, which every ``optional`` compares equal to."""

    def __repr__(self) -> str:
        return "nullopt"

    def __bool__(self) -> bool:
        return False


#: ``std::nullopt`` itself: a value, because it is read by name.
nullopt = nullopt_t()


class optional:
    """``std::optional<T>``: a value, or nothing.

    ``has_value()`` and a bare ``if (o)`` say whether one is there; ``value()`` answers it or
    throws ``std::bad_optional_access``, ``value_or(d)`` answers ``d`` when it is not.
    """

    __slots__ = ("_value",)

    #: The element type, which an instance made from a template is given.
    element: Any = None

    def __init__(self, value: Any = None) -> None:
        self._value = None if isinstance(value, nullopt_t) else value

    def __repr__(self) -> str:
        return f"optional({self._value!r})"

    def has_value(self) -> bool:
        return self._value is not None

    def __bool__(self) -> bool:
        return self._value is not None

    def value(self) -> Any:
        if self._value is None:
            raise CppOutOfRange("bad optional access")
        return self._value

    def value_or(self, fallback: Any) -> Any:
        return fallback if self._value is None else self._value

    def reset(self) -> None:
        self._value = None

    def emplace(self, value: Any = None) -> Any:
        self._value = value
        return value

    def swap(self, other: optional) -> None:
        self._value, other._value = other._value, self._value

    def __deref__(self) -> Any:
        return self.value()

    def __getitem__(self, index: int) -> Any:
        """``o[0]``: what ``*o`` is, which is how a dereference of one is written."""
        if index != 0:
            raise IndexError(f"an optional holds one value, not {index} of them")
        return self.value()

    def __eq__(self, other: object) -> bool:
        if isinstance(other, nullopt_t):
            return self._value is None
        if isinstance(other, optional):
            return self._value == other._value
        return self._value == other

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = None  # type: ignore[assignment]


def make_optional(value: Any = None) -> optional:
    """``std::make_optional(v)``: an optional holding ``v``."""
    return optional(value)
