"""``cppyy.ll``: the low-level parts - casts, addresses, and C++ signals as exceptions.

A cast of a number to a fundamental type is the conversion C++ makes
(``ll.cast['int'](3.7)`` is ``3``, ``ll.cast['unsigned char'](300)`` is
``44``); a cast of an object to a class is the object seen as that class,
which here is the object itself - Python's objects know their own type.
Signals are not raised by translated C++, so turning them into exceptions
changes nothing.
"""

from __future__ import annotations

import ctypes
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
    "as_ctypes",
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


class _Handle(ctypes.c_void_p):
    """Hold the translated object and its address together until the call returns."""

    _keepalive: tuple[Any, Any]


def as_ctypes(obj: Any, byref: bool = False) -> ctypes.c_void_p:
    """Return an opaque handle, or a pointer to a writable slot containing the handle.

    A translated object has no native C++ storage. Only the indirect slot is dereferenceable.
    Keep the object and its slot alive for the lifetime of the ctypes pointer.
    """
    handle = addressof(obj, byref=byref)
    pointer = _Handle(handle)
    pointer._keepalive = obj, handle
    return pointer


def _numeric(kind: Any) -> np.dtype[Any] | None:
    from ..cppstd.containers import element_type

    try:
        found = element_type(kind)
    except TypeError:
        return None
    return found if isinstance(found, np.dtype) else None


class _Cast:
    """``cast[T](value)``: ``value`` as the type ``T``, by C++'s conversion for a number."""

    def __getitem__(self, kind: Any) -> Callable[[Any], Any]:
        pointer = isinstance(kind, str) and kind.endswith("*")
        dtype = _numeric(kind[:-1].strip() if pointer else kind)

        def cast(value: Any) -> Any:
            if pointer and dtype is not None:
                return _cast_pointer(value, dtype)
            if dtype is None:
                return value if not isinstance(value, int) else bind_object(value, kind)
            return np.array(value).astype(dtype).item()

        return cast


#: ``cppyy.ll.cast`` and its C++ spellings, all one here.
cast = static_cast = reinterpret_cast = dynamic_cast = _Cast()


class LowLevelView:
    """Typed low-level view over a contiguous NumPy buffer (matches ``cppyy.ll`` views)."""

    def __init__(
        self, data: np.ndarray[Any, Any], *, array: bool = False,
        managed: bool = False, null: bool = False, owner: LowLevelView | None = None,
    ) -> None:
        self.__cpp_array__ = array
        self.__python_owns__ = managed
        self._buffer: np.ndarray[Any, Any] | None = data
        self._null = null
        self._owner = owner

    @property
    def _data(self) -> np.ndarray[Any, Any]:
        if self._owner is not None:
            _ = self._owner._data
        if self._buffer is None:
            raise ReferenceError("This low-level view has been released.")
        return self._buffer

    def _release(self, *, array: bool) -> None:
        if self._owner is not None:
            raise TypeError("Release the original buffer, not a cast view.")
        if array != self.__cpp_array__:
            raise TypeError("Pair array_new with array_delete and malloc with free.")
        self._buffer = None

    def _check_access(self) -> None:
        if self._null:
            raise ReferenceError("Cannot dereference a null pointer.")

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
        self._buffer = self._data.reshape(shape)

    def __len__(self) -> int:
        return len(self._data)

    def __getitem__(self, index: Any) -> Any:
        self._check_access()
        item = self._data[index]
        return item.item() if isinstance(item, np.generic) else item

    def __setitem__(self, index: Any, value: Any) -> None:
        self._check_access()
        self._data[index] = value


def _cast_pointer(value: Any, dtype: np.dtype[Any]) -> LowLevelView:
    """Only cast known, contiguous buffers. An integer alone cannot say how far to read."""
    from .pointers import is_null

    if is_null(value):
        return LowLevelView(np.empty(0, dtype=dtype), null=True)
    data = value._data if isinstance(value, LowLevelView) else value
    if not isinstance(data, np.ndarray) or not data.flags.c_contiguous or data.dtype.hasobject:
        raise TypeError("Cast a contiguous numeric array or a low-level buffer.")
    owner = value if isinstance(value, LowLevelView) else None
    return LowLevelView(data.reshape(-1).view(dtype), owner=owner)


def _alloc_array(kind: Any, size: int) -> np.ndarray[Any, Any]:
    dtype = _numeric(kind)
    return np.zeros(int(size), dtype=dtype if dtype is not None else object)


class _ArrayNew:
    """``cppyy.ll.array_new``: supports both ``array_new[T](n)`` and ``array_new(T, n)``."""

    def __call__(self, kind: Any, size: int) -> np.ndarray[Any, Any]:
        return _alloc_array(kind, size)

    def __getitem__(self, kind: Any) -> Callable[[int], LowLevelView]:
        def allocate(size: int, managed: bool = False) -> LowLevelView:
            return LowLevelView(_alloc_array(kind, size), array=True, managed=managed)

        return allocate


#: ``cppyy.ll.array_new``: subscriptable (``array_new['int'](n)``) or direct call.
array_new = _ArrayNew()


def array_delete(array: Any) -> None:
    """Invalidate the C++ array view. Direct NumPy allocations obey Python lifetimes."""
    if isinstance(array, LowLevelView):
        array._release(array=True)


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
    """Release a buffer allocated by ``malloc``."""
    if isinstance(ptr, LowLevelView):
        ptr._release(array=False)


def set_signals_as_exception(on: bool, *args: Any) -> bool:
    """Turn C++ signals into exceptions, or not; translated C++ raises none either way."""
    return True


@contextmanager
def signals_as_exception(*args: Any) -> Iterator[None]:
    """``with cppyy.ll.signals_as_exception():``, which has no signal to catch here."""
    yield
