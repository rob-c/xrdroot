"""String members of classes a script declares in C++, as PyROOT hands them to Python.

A ``std::string`` member stays one however it is set: ``tool.name = "x"`` converts the
Python string, and ``tool.name.c_str()`` then works, as on cppyy's. The translation keeps a
``std::string`` as a Python string, so what a member gives back is one that answers to
C++'s names too; a ``TString`` member set from Python becomes a ``TString``.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .strings import TString

__all__ = ["MemberString", "keep_strings"]


class MemberString(str):
    """A ``std::string`` read from a member: a Python string with C++'s questions."""

    def c_str(self) -> str:
        return str(self)

    data = c_str

    def size(self) -> int:
        return len(self)

    length = size

    def empty(self) -> bool:
        return not self


#: What a Python string becomes in a member of each C++ string type.
_HELD = {"std::string": MemberString, "string": MemberString, "TString": TString}


class _StringMember:
    """A data member that is a string, whatever Python sets it to."""

    def __init__(self, name: str, held: type) -> None:
        self._name, self._held = name, held

    def __get__(self, obj: Any, owner: Any = None) -> Any:
        if obj is None:
            return self
        try:
            return obj.__dict__[self._name]
        except KeyError:
            raise AttributeError(self._name) from None

    def __set__(self, obj: Any, value: Any) -> None:
        obj.__dict__[self._name] = self._held(value) if isinstance(value, str) else value


def keep_strings(classes: Iterable[Any]) -> None:
    """Make the string members of each class among ``classes`` ones Python cannot retype."""
    for cls in classes:
        if isinstance(cls, type) and "_cxx_layout_" in cls.__dict__:
            for name, spelled, _comment, dims in cls.__dict__["_cxx_layout_"][2]:
                if spelled in _HELD and not dims and name not in cls.__dict__:
                    setattr(cls, name, _StringMember(name, _HELD[spelled]))
