"""``cppyy.ll``: the low-level parts - casts, addresses, and C++ signals as exceptions.

A cast of a number to a fundamental type is the conversion C++ makes
(``ll.cast['int'](3.7)`` is ``3``, ``ll.cast['unsigned char'](300)`` is
``44``); a cast of an object to a class is the object seen as that class,
which here is the object itself - Python's objects know their own type.
Signals are not raised by translated C++, so turning them into exceptions
changes nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import numpy as np

from .pointers import addressof, bind_object, nullptr

__all__ = [
    "cast",
    "static_cast",
    "reinterpret_cast",
    "dynamic_cast",
    "addressof",
    "nullptr",
    "LowLevelView",
    "array_new",
    "array_delete",
    "malloc",
    "free",
    "FatalError",
    "BusError",
    "SegmentationViolation",
    "IllegalInstruction",
    "AbortSignal",
    "set_signals_as_exception",
    "signals_as_exception",
]


class FatalError(Exception):
    """A C++ signal, raised as a Python exception."""


class BusError(FatalError):
    pass


class SegmentationViolation(FatalError):
    pass


class IllegalInstruction(FatalError):
    pass


class AbortSignal(FatalError):
    pass


def _numeric(kind: str) -> np.dtype[Any] | None:
    from ..cppstd.containers import element_type

    try:
        found = element_type(kind)
    except TypeError:
        return None
    return found if isinstance(found, np.dtype) else None


class _Cast:
    """``cast[T](value)``: ``value`` as the type ``T``, by C++'s conversion for a number."""

    def __getitem__(self, kind: Any) -> Callable[[Any], Any]:
        dtype = _numeric(kind) if isinstance(kind, str) else None

        def cast(value: Any) -> Any:
            if dtype is None:
                return value if not isinstance(value, int) else bind_object(value, kind)
            return np.array(value).astype(dtype).item()

        return cast


#: ``cppyy.ll.cast`` and its C++ spellings, all one here.
cast = static_cast = reinterpret_cast = dynamic_cast = _Cast()


class LowLevelView:
    """Typed low-level view over a contiguous NumPy buffer (matches ``cppyy.ll`` views)."""

    def __init__(self, data: np.ndarray[Any, Any]) -> None:
        self._data = data

    @property
    def typecode(self) -> str:
        return str(self._data.dtype.char)

    @property
    def itemsize(self) -> int:
        return int(self._data.itemsize)

    @property
    def shape(self) -> tuple[int, ...]:
        return tuple(int(dim) for dim in self._data.shape)

    @property
    def __array_interface__(self) -> dict[str, Any]:
        return dict(self._data.__array_interface__)

    def reshape(self, shape: tuple[int, ...]) -> None:
        """Resize/reshape the underlying view in place, as ``cppyy.ll`` views do."""
        self._data = self._data.reshape(shape)

    def __len__(self) -> int:
        return len(self._data)

    def __getitem__(self, index: Any) -> Any:
        item = self._data[index]
        return item.item() if isinstance(item, np.generic) else item

    def __setitem__(self, index: Any, value: Any) -> None:
        self._data[index] = value


def _alloc_array(kind: Any, size: int) -> np.ndarray[Any, Any]:
    dtype = _numeric(str(kind))
    return np.zeros(int(size), dtype=dtype if dtype is not None else object)


class _ArrayNew:
    """``cppyy.ll.array_new``: supports both ``array_new[T](n)`` and ``array_new(T, n)``."""

    def __call__(self, kind: Any, size: int) -> np.ndarray[Any, Any]:
        return _alloc_array(kind, size)

    def __getitem__(self, kind: Any) -> Callable[[int], LowLevelView]:
        def allocate(size: int) -> LowLevelView:
            return LowLevelView(_alloc_array(kind, size))

        return allocate


#: ``cppyy.ll.array_new``: subscriptable (``array_new['int'](n)``) or direct call.
array_new = _ArrayNew()


def array_delete(array: Any) -> None:
    """``array_delete``: what Python's collector does once nothing refers to the array."""


class _Malloc:
    """``cppyy.ll.malloc``: ``malloc[T](n)`` typed view or raw byte buffer ``malloc(n)``."""

    def __call__(self, size: int) -> LowLevelView:
        return LowLevelView(np.zeros(int(size), dtype=np.uint8))

    def __getitem__(self, kind: Any) -> Callable[[int], LowLevelView]:
        def allocate(size: int) -> LowLevelView:
            return LowLevelView(_alloc_array(kind, size))

        return allocate


#: ``cppyy.ll.malloc`` and ``cppyy.ll.free``.
malloc = _Malloc()


def free(ptr: Any) -> None:
    """``cppyy.ll.free``: release a ``malloc`` buffer (managed by Python's GC here)."""


def set_signals_as_exception(on: bool, *args: Any) -> bool:
    """Turn C++ signals into exceptions, or not; translated C++ raises none either way."""
    return True


@contextmanager
def signals_as_exception(*args: Any) -> Iterator[None]:
    """``with cppyy.ll.signals_as_exception():``, which has no signal to catch here."""
    yield
