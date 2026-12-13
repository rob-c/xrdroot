"""What every class of the event display starts from: its name, its members and its refusals.

A method the display has in ROOT and not here says so by name. What is raised is also an
``AttributeError``, so that asking whether an object has a method is still answered no.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.reflection import TClass

__all__ = ["MissingMethod", "Rooted", "accessors", "cxx_name"]


class MissingMethod(UnsupportedFeatureError, AttributeError):
    """A method ROOT's event display has and this one does not."""


def cxx_name(cls: type) -> str:
    """ROOT's name of a class: the one a macro declared it by, or the display's own."""
    layout = cls.__dict__.get("_cxx_layout_")
    return str(layout[0]) if layout else str(getattr(cls, "__cpp_name__", cls.__name__))


class Rooted:
    """A class of ``ROOT::Experimental``: it knows its name, and refuses what it has not."""

    __cpp_name__ = "ROOT::Experimental"

    def __init_subclass__(cls, **named: Any) -> None:
        super().__init_subclass__(**named)
        if "_cxx_layout_" not in cls.__dict__ and "__cpp_name__" not in cls.__dict__:
            cls.__cpp_name__ = f"ROOT::Experimental::{cls.__name__}"

    def IsA(self) -> TClass:
        return TClass(cxx_name(type(self)), type(self))

    @classmethod
    def Class(cls) -> TClass:
        return TClass(cxx_name(cls), cls)

    def __getattr__(self, name: str) -> Any:
        if not name[:1].isupper():
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")
        raise MissingMethod(
            f"{cxx_name(type(self))}::{name} is not supported: xrdroot's event display builds "
            "the scene ROOT builds in batch mode, and this is not among the methods it has")


def _getter(member: str) -> Callable[[Any], Any]:
    def get(self: Any) -> Any:
        return getattr(self, member)

    return get


def _setter(member: str, kind: Callable[[Any], Any], stamped: bool,
            projected: bool) -> Callable[..., None]:  # fmt: skip
    def put(self: Any, value: Any = True) -> None:
        setattr(self, member, kind(value))
        if stamped:
            self.StampObjProps()
        for other in self._projecteds() if projected else ():
            getattr(other, put.__name__)(value)

    return put


def accessors(*, stamped: bool = False, projected: bool = False,
              **kinds: Callable[[Any], Any]) -> Callable[[type], type]:  # fmt: skip
    """Give a class ``GetX`` and ``SetX`` for each member ``fX`` named, with what its value is
    made when it is set; ``stamped`` where setting one is a change to send to the page, and
    ``projected`` where it is made to what stands for the element on a plane too."""

    def given(cls: type) -> type:
        for name, kind in kinds.items():
            put = _setter(f"f{name}", kind, stamped, projected)
            for prefix, made in {"Get": _getter(f"f{name}"), "Set": put}.items():
                if prefix + name not in cls.__dict__:
                    made.__name__ = made.__qualname__ = prefix + name
                    setattr(cls, prefix + name, made)
        return cls

    return given
