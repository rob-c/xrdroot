"""Pointers as cppyy hands them to Python: addresses, objects bound to them, and ``nullptr``.

There is no memory to point into here, only objects. An address is a number
standing for one object while it lives - the number ``addressof`` gives,
which ``bind_object`` turns back into the object, seen as the class asked
for. ``nullptr`` is C++'s null pointer, and binding it to a class gives that
class's null object: false, refusing to be compared with ``None`` - the
mistake ROOT 6.40 stopped allowing - and equal to another null.
"""

from __future__ import annotations

import ctypes
import weakref
from typing import Any

__all__ = ["nullptr", "addressof", "bind_object", "is_null"]


class _NullPtr:
    """``cppyy.nullptr``: C++'s null pointer, false and printed as ``nullptr``."""

    _made: _NullPtr | None = None

    def __hash__(self) -> int:
        return hash(0)

    def __new__(cls) -> _NullPtr:
        if cls._made is None:
            cls._made = super().__new__(cls)
        return cls._made

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "nullptr"


#: ``cppyy.nullptr``.
nullptr = _NullPtr()

#: The null object of each class, made once.
_NULLS: dict[type, type] = {}


class _Slot(ctypes.c_void_p):
    """A stable location for the handle of a translated object while references exist."""

    owner: Any


#: Retain a slot only while an address or a ctypes pointer is using it.
_SLOTS: weakref.WeakValueDictionary[int, _Slot] = weakref.WeakValueDictionary()


class _Reference(int):
    """A pointer-to-pointer integer whose lifetime keeps its slot and owner alive."""

    slot: _Slot

    def __new__(cls, owner: Any, address: int) -> _Reference:
        slot = _SLOTS.get(id(owner))
        if slot is None:
            slot = _Slot(address)
            slot.owner = owner
            _SLOTS[id(owner)] = slot
        result = super().__new__(cls, ctypes.addressof(slot))
        result.slot = slot
        return result

    @property
    def value(self) -> int:
        """The current handle, including any write to the slot through ctypes."""
        return self.slot.value or 0

    @value.setter
    def value(self, address: int) -> None:
        self.slot.value = address


def addressof(obj: Any, field: Any = None, byref: bool = False) -> Any:
    """Member addresses are assignable cells. An indirect address holds a pointer slot."""
    from ..pyroot.core.objects import addressof as roots

    if field is not None:
        return roots(obj, field)
    address = 0 if is_null(obj) else int(roots(obj))
    return _Reference(obj, address) if byref else address


def is_null(obj: Any) -> bool:
    """Is ``obj`` a null pointer: ``nullptr``, ``None``, ``0`` or a class's null object?"""
    if obj is None or obj is nullptr or type(obj) in _NULLS.values():
        return True
    return isinstance(obj, int) and not isinstance(obj, bool) and obj == 0


def bind_object(address: Any, kind: Any, *, cast: bool = False) -> Any:
    """Resolve a handle, preserving the dynamic type and rejecting unrelated checked casts.

    No untrusted address is dereferenced. Both Python interfaces share one handle registry.
    """
    from ..pyroot.core.objects import BindObject

    cls = _class(kind)
    if isinstance(address, (ctypes.c_void_p, _Reference)):
        address = address.value
    if is_null(address):
        return object.__new__(_null_class(cls))
    found = BindObject(address, cls)
    if cast and not isinstance(found, cls):
        raise TypeError(f"cannot cast {type(found).__name__} to {cls.__name__}")
    return found


def _class(kind: Any) -> type:
    if isinstance(kind, type):
        return kind
    from ..cppstd.containers import element_type
    from ..pyroot.stl import _resolve_root_type

    name = str(kind).strip().removeprefix("::")
    found = element_type(name) if name.startswith("std::") else _resolve_root_type(name)
    if not isinstance(found, type) or getattr(found, "opaque", False):
        raise TypeError(f"{kind!r} is not a known C++ class")
    return found


def _null_class(cls: type) -> type:
    """The class of ``cls``'s null objects: a ``cls`` that is false and refuses ``== None``."""
    made = _NULLS.get(cls)
    if made is None:
        members = {"_cxx_null_": True, "__bool__": _false, "__eq__": _equal, "__ne__": _unequal,
                   "__hash__": _zero_hash, "__repr__": _null_repr,
                   "__str__": _null_repr, "__getattr__": _dereferenced}  # fmt: skip
        made = _NULLS[cls] = type(cls.__name__, (cls,), members)
    return made


def _false(self: Any) -> bool:
    return False


def _equal(self: Any, other: Any) -> bool:
    if other is None:
        raise TypeError(
            "a C++ null pointer is not compared with None: test it with bool(), or compare it "
            "with cppyy.nullptr"
        )
    if type(other) in _NULLS.values():
        return type(self) is type(other)
    return is_null(other)


def _zero_hash(self: Any) -> int:
    return hash(0)


def _dereferenced(self: Any, name: str) -> Any:
    if name.startswith("__"):
        raise AttributeError(name)
    raise ReferenceError(f"attempt to read {name!r} through a null {type(self).__name__} pointer")


def _unequal(self: Any, other: Any) -> bool:
    return not _equal(self, other)


def _null_repr(self: Any) -> str:
    return f"<cppyy.gbl.{type(self).__name__} object at 0x0>"
