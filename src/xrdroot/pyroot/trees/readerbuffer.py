"""A reader's numeric branch buffer, shared by its pointers, leaves and fill address.

Reading another entry reloads this buffer from the immutable batch. Merely
selecting the same entry again, or restarting the reader's cursor, does
not reload it. Each branch loads when its reader is first dereferenced.
"""

from __future__ import annotations

import operator
from typing import Any

import numpy as np

from ._base import _BackRef
from .leaflist import TYPE_NAMES

__all__ = ["ReaderBuffer", "ReaderPointer", "buffer_for"]

#: Fixed numeric leaf types; text and object branches retain their existing readers.
DTYPES = {name: np.dtype(code) for code, name in TYPE_NAMES.items() if code != "C"}
DTYPES.update(Long_t=np.dtype("int64"), ULong_t=np.dtype("uint64"))


def _converted(value: Any, dtype: np.dtype[Any]) -> Any:
    """Convert before NumPy stores: narrow C++ integers wrap rather than raising on NumPy2."""
    if dtype.kind == "b":
        return bool(value)
    if dtype.kind in "iu":
        bits = dtype.itemsize * 8
        number = int(value) & ((1 << bits) - 1)
        return number - (1 << bits) if dtype.kind == "i" and number >> (bits - 1) else number
    return dtype.type(value)


class ReaderPointer:
    """A bound branch address; moving a reader to another tree does not retarget it."""

    _cint_cell = True

    def __init__(self, buffer: ReaderBuffer, index: int) -> None:
        self.buffer = buffer
        self.index = index

    @property
    def value(self) -> Any:
        return self[0]

    @value.setter
    def value(self, value: Any) -> None:
        self[0] = value

    def __len__(self) -> int:
        return self.buffer.size - self.index

    def __getitem__(self, index: Any) -> Any:
        if isinstance(index, slice):
            if index.stop is not None or index.step is not None:
                raise TypeError("A reader pointer offset uses an open slice without a step.")
            start = 0 if index.start is None else operator.index(index.start)
            return self.buffer.reference(self.index + start)
        return self.buffer.item(self.index + operator.index(index))

    def __setitem__(self, index: int, value: Any) -> None:
        self.buffer.write(self.index + operator.index(index), value)


class ReaderBuffer:
    """One numeric leaf's current memory, not a view that can modify saved entries.

    A counted leaf's magnitude changes from entry to entry - ``arr[n]/I`` holds what its
    counter says of each one - so the block the reader borrows is that long, and it is the
    reader's own block rather than the fill's address: ROOT's reader writes into the block the
    entry is loaded in, which is this one, and the entries a file saved are never touched.
    """

    tree: _BackRef[Any] = _BackRef("tree")

    def __init__(self, tree: Any, leaf: Any, dtype: np.dtype[Any]) -> None:
        self.tree = tree
        self.leaf = leaf
        self.dtype = dtype
        #: Does the leaf's own counter say how many values an entry holds?
        self.counted: bool = leaf.counter is not None
        self.size: int = 0 if self.counted else leaf.size
        self.entry = -1
        self.data = np.empty(self.size, dtype=dtype)
        self.address = None if self.counted else tree._addresses.get(leaf.column)
        if self.address is None and not self.counted and tree._store is not None:
            # A member of an object is no slot of its own: its column names the member inside
            # the object the branch holds, and every value of it is read through that object.
            slot = tree._store.slots.get(leaf.column)
            self.address = None if slot is None else slot.address
        self._pointers: dict[int, ReaderPointer] = {}

    def read(self, entry: int) -> Any:
        if self.entry != entry:
            self.reload(entry)
        return self.peek()

    def reload(self, entry: int) -> None:
        # A direct branch GetEntry reads even the same entry into its existing storage.
        value = self.tree._value_at(self.leaf.column, entry)
        if self.counted:
            self._hold(np.asarray(value).reshape(-1))
        elif self.address is not None:
            self.address.put(value.item() if isinstance(value, np.generic) else value)
        elif self.size == 1 and not isinstance(value, np.ndarray):
            # A leaf of one number, held in the block: the value is that number already, and the
            # array and its reshaping to put it in a block of one cost more than the store - a
            # read loop of a plain leaf is millions of these (:meth:`peek` keeps the type).
            self.data[0] = value
        else:
            self.data[:] = np.asarray(value).reshape(-1)
        self.entry = entry

    def _hold(self, values: Any) -> None:
        """Take the values of a counted leaf into the block, as long as the entry says."""
        self.size = int(values.size)
        if len(self.data) < self.size:
            # The block grows to the longest entry yet and no further: a loop over entries
            # of the same length - the common case - allocates once.
            self.data = np.empty(self.size, dtype=self.dtype)
        self.data[: self.size] = values

    def peek(self) -> Any:
        if self.counted:
            return self.data[: self.size]
        if self.address is not None:
            return self.address.get(None if self.size == 1 else self.size)
        return self.data[0] if self.size == 1 else self.data

    def item(self, index: int) -> Any:
        self._check(index)
        value = self.peek()
        found = value if self.size == 1 else value[index]
        return found.item() if isinstance(found, np.generic) else found

    def write(self, index: int, value: Any) -> None:
        self._check(index)
        converted = _converted(value, self.dtype)
        if self.address is None:
            self.data[index] = converted
        elif self.size == 1:
            self.address.put(converted)
        else:
            values = self.address.get(self.size)
            values[index] = converted
            self.address.put(values)

    def reference(self, index: int = 0) -> ReaderPointer:
        index = operator.index(index)
        if not 0 <= index <= self.size:
            raise IndexError(f"a reader buffer has {self.size} values, not address {index}")
        if index not in self._pointers:
            self._pointers[index] = ReaderPointer(self, index)
        return self._pointers[index]

    def _check(self, index: int) -> None:
        if not 0 <= index < self.size:
            raise IndexError(f"a reader buffer has {self.size} values, not element {index}")


def buffer_for(tree: Any, leaf: Any) -> ReaderBuffer | None:
    """A numeric leaf borrows mutable storage, whether its length is fixed or counted by its own
    counter; a collection or an object branch is read whole and stays intact."""
    dtype = DTYPES.get(leaf.typename)
    if dtype is None or leaf.text or leaf.vector:
        return None
    buffers: dict[str, ReaderBuffer] = tree._reader_buffers
    if leaf.column not in buffers:
        buffers[leaf.column] = ReaderBuffer(tree, leaf, dtype)
    return buffers[leaf.column]
