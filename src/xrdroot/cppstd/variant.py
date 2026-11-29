"""``std::variant<T...>``: one value of one of several types, and which one it is.

A variant is a *value*: assigning a ``double`` to a ``variant<int, double>`` puts the double
inside it and says so, and which alternative it holds is its ``index()``. Python has no such
type, so :class:`variant` keeps the value and the alternative it was given, and ``std::get<T>``
asks whether the one it names is the one held - throwing ``std::bad_variant_access`` when it is
not, as C++ does.
"""

from __future__ import annotations

from typing import Any

from .objects import CppException

__all__ = ["variant", "bad_variant_access", "get", "holds_alternative", "variant_alternative",
           "alternative_of"]  # fmt: skip


class bad_variant_access(CppException):
    """``std::bad_variant_access``: what ``std::get`` throws when the alternative is another."""

    def __init__(self) -> None:
        super().__init__("bad_variant_access")

    def what(self) -> str:
        return "bad_variant_access"


class variant:
    """``std::variant<T...>``: a value, and which of the template's types it is held as.

    ``__cpp_params__`` is the tuple of alternative types the template was given, so that a type
    the value cannot be read as - and cannot be converted to - is refused the way C++ refuses it.
    """

    __slots__ = ("_value", "_index")

    #: The alternatives, in the order the template names them.
    __cpp_params__: tuple[Any, ...] = ()
    #: The type, spelled as C++ spells it.
    __cpp_name__ = "std::variant"

    def __init__(self, value: Any = None, index: int | None = None) -> None:
        self._value = value
        self._index = alternative_of(self.__cpp_params__, value) if index is None else int(index)

    def __repr__(self) -> str:
        return f"variant({self._value!r})"

    def index(self) -> int:
        return self._index

    def valueless_by_exception(self) -> bool:
        return False

    def __deref__(self) -> Any:
        return self._value

    def __getitem__(self, index: int) -> Any:
        if index != 0:
            raise IndexError(f"a variant holds one value, not {index} of them")
        return self._value

    def __bool__(self) -> bool:
        return bool(self._value)

    def __eq__(self, other: object) -> bool:
        """``v == w``: the same alternative holding an equal value, as C++ compares two."""
        if not isinstance(other, variant):
            return NotImplemented
        return self._index == other._index and bool(self._value == other._value)

    def __ne__(self, other: object) -> bool:
        equal = self.__eq__(other)
        return equal if equal is NotImplemented else not equal

    __hash__ = None  # type: ignore[assignment]

    def holds(self, alternative: Any) -> bool:
        """``holds_alternative<T>(v)``: is the alternative ``alternative`` the one held?"""
        return bool(self._alternative_name() == alternative)

    def _alternative_name(self) -> Any:
        params = self.__cpp_params__
        return params[self._index] if 0 <= self._index < len(params) else None


#: The spellings of C++'s types as the translator writes them, by the Python type they hold.
HOLDS = {
    "bool": (bool,),
    "int": (int,), "long": (int,), "short": (int,), "char": (int,), "long long": (int,),
    "unsigned": (int,), "unsigned int": (int,), "unsigned long": (int,),
    "unsigned long long": (int,), "size_t": (int,), "ssize_t": (int,), "ptrdiff_t": (int,),
    "double": (float,), "float": (float,), "long double": (float,),
    "string": (str,), "std::string": (str,), "TString": (str,), "basic_string": (str,),
}  # fmt: skip


def alternative_of(params: tuple[Any, ...], value: Any) -> int:
    """Which alternative a value is held as: the first its Python type belongs to.

    A class the template was given as itself - a class of a program's - is matched by
    ``isinstance``; a standard type named by its C++ spelling is matched through ``HOLDS``.
    """
    held = _as_class(params, value)
    if held is not None:
        return held
    kinds = _python_kinds(value)
    for index, spelling in enumerate(_spelling(each) for each in params):
        if any(kind in HOLDS.get(spelling, ()) for kind in kinds):
            return index
    return 0


def _as_class(params: tuple[Any, ...], value: Any) -> int | None:
    """The alternative a class of the program's holds ``value``, when one of them does."""
    if isinstance(value, bool):
        return None
    for index, alternative in enumerate(params):
        if isinstance(alternative, type) and isinstance(value, alternative):
            return index
    return None


def _python_kinds(value: Any) -> tuple[type, ...]:
    """The Python types a standard alternative is matched against: one per value kind."""
    if isinstance(value, bool):
        return (bool,)
    if isinstance(value, float):
        return (float,)
    if isinstance(value, str):
        return (str,)
    return (int,)


def _spelling(alternative: Any) -> str:
    """A type as the translator spells it: a name, or a class's own ``__cpp_name__``."""
    if isinstance(alternative, str):
        return alternative
    name = getattr(alternative, "__cpp_name__", None) or getattr(alternative, "__name__", "")
    return str(name)


def get(alternative: Any, *values: Any) -> Any:
    """``std::get<T>(v)`` or ``std::get<i>(v)``: the value, if that is the alternative held."""
    if len(values) != 1 or not isinstance(values[0], variant):
        raise TypeError("std::get here reads one alternative and one variant")
    held: variant = values[0]
    if isinstance(alternative, int):
        if alternative != held.index():
            raise bad_variant_access()
        return held._value
    if not held.holds(alternative):
        raise bad_variant_access()
    return held._value


def holds_alternative(alternative: Any, given: Any) -> bool:
    """``std::holds_alternative<T>(v)``: is the variant holding a ``T``?"""
    return isinstance(given, variant) and given.holds(alternative)


def variant_alternative(given: Any) -> Any:
    """``std::variant_alternative<i, V>``: the alternative the variant holds."""
    return given._alternative_name() if isinstance(given, variant) else None
