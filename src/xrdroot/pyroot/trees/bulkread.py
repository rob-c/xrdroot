"""``TBranch::GetBulkRead``: a whole basket of entries read into a buffer at once.

ROOT's bulk-read API is how a scan of one branch's numbers avoids the per-entry
cost of addresses: ``GetBulkEntries`` reads the basket holding an entry into a
``TBuffer``, byte-swapped into the machine's own order, and ``GetEntriesSerialized``
reads the same entries with the bytes as the file wrote them, for a caller that
would rather deserialise them itself. The caller then walks the buffer with a
pointer - the entries end to end, one entry's bytes after another - which is why
a basket of eighty thousand floats costs one read instead of eighty thousand.

Both answer the number of entries now in the buffer, and both only start at a
basket's first entry: ROOT says "only from full clusters", because the point of
the API is to hand back a whole basket, not part of one. A negative answer is
ROOT's failure signal, and the negative numbers it returns are the ones a caller
here can meet: ``-1`` for a branch that is disabled, of more than one leaf, or of
a leaf whose bytes are not its values (a string, a container, a packed float),
and for an entry that is not the first of its basket.

``frombuf`` is what a caller of ``GetEntriesSerialized`` deserialises with, in
ROOT's ``Bytes.h``: one number read big-endian out of the buffer and written
where the caller's pointer says.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...cppstd.objects import DTYPES as CPP_DTYPES
from ..core.buffers import TBuffer
from .reading import _basket_at

__all__ = ["TBulkBranchRead", "frombuf"]

#: The NumPy type of each leaf type name, in the machine's own byte order. A leaf whose type
#: is not here holds something other than a number an entry at a time - a string, a
#: container, a packed float - and has no bulk read.
BULK_TYPES: dict[str, str] = {
    "Bool_t": "?",
    "Char_t": "i1",
    "UChar_t": "u1",
    "Short_t": "i2",
    "UShort_t": "u2",
    "Int_t": "i4",
    "UInt_t": "u4",
    "Long_t": "i8",
    "ULong_t": "u8",
    "Long64_t": "i8",
    "ULong64_t": "u8",
    "Float_t": "f4",
    "Double_t": "f8",
}


class TBulkBranchRead:
    """``ROOT::Experimental::Internal::TBulkBranchRead``: one branch's baskets, in bulk.

    One of these belongs to a branch - ``TBranch::GetBulkRead`` answers the branch's own -
    and says which entry was read last only through the buffer it was handed.
    """

    def __init__(self, branch: Any) -> None:
        self._branch = branch

    def __repr__(self) -> str:
        return f"<TBulkBranchRead of {self._branch.GetName()!r}>"

    def SupportsBulkRead(self) -> bool:
        """``SupportsBulkRead()``: whether this branch's entries can be read in bulk.

        ROOT's condition is one leaf of a type it can read in place; here a leaf of anything
        but a plain number - a string, a container, a packed float - is one whose bytes are
        not its values, so it is the same condition.
        """
        return self._dtype() is not None

    def GetBulkEntries(self, entry: Any, user_buffer: TBuffer,
                       count_buffer: TBuffer | None = None) -> int:
        """``GetBulkEntries(entry, buf)``: the basket holding ``entry``, byte-swapped.

        The buffer is given the basket's own bytes - its key and the entries after it - and
        left with its offset on the first entry, so that ``GetCurrent`` answers them. Of the
        count buffer ROOT's ``GetEntriesSerialized`` alone takes one, and it is passed on to
        that call for a leaf whose number of values an entry holds is another branch's.
        """
        found = self._region(entry)
        if isinstance(found, int):
            return found
        basket, native, count = found
        raw = _entries(basket, count * native.itemsize)
        swapped = np.frombuffer(raw, dtype=native.newbyteorder(">")).astype(native, copy=False)
        self._fill(user_buffer, basket, swapped.tobytes(), native)
        return int(count)

    def GetEntriesSerialized(self, entry: Any, user_buffer: TBuffer,
                             count_buffer: TBuffer | None = None) -> int:
        """``GetEntriesSerialized(entry, buf[, count_buf])``: the same basket, unswapped.

        The bytes are the file's, so a caller reads each entry with ``frombuf`` - which is
        one pass over the data instead of two when it is going to deserialise anyway. The
        buffer is left with the file's own byte order on it, so that an element read out of
        it is the number the file wrote - which is what ``frombuf`` would have made it - and
        ``frombuf`` itself has nothing left to do. Given a count buffer and a branch whose
        values are counted, that branch's entries are read into it the same way, so a caller
        knows how many values each entry holds.
        """
        found = self._region(entry)
        if isinstance(found, int):
            return found
        basket, native, count = found
        self._fill(user_buffer, basket, _entries(basket, count * native.itemsize),
                   native.newbyteorder(">"))
        counted = self._counted()
        if count_buffer is not None and counted is not None:
            if counted.GetBulkRead().GetEntriesSerialized(entry, count_buffer) < 0:
                return -1  # ROOT's "Failed to read count leaf"
        return int(count)

    def _counted(self) -> Any:
        """The branch counting this leaf's values, or ``None`` for a leaf of one value."""
        leaves = self._branch._info.leaves
        counter = leaves[0].counter if leaves else None
        owner = self._branch._tree if counter is not None else None
        return None if owner is None else owner.GetBranch(counter)

    def _dtype(self) -> Any:
        """The element type of this branch's entries, or ``None`` for a branch read otherwise."""
        leaves = self._branch._info.leaves
        if len(leaves) != 1 or self._refused():
            return None
        return _dtype_of(leaves[0].typename)

    def _refused(self) -> bool:
        """Whether the branch is one ROOT reads no entry of in bulk: disabled, or of a
        class rather than a leaf of numbers."""
        if not self._branch.GetStatus():
            return True
        return bool(self._branch._info.classname)

    def _region(self, entry: Any) -> Any:
        """The basket holding ``entry``, its dtype, the entry it starts at, and its count -
        or the negative number ROOT answers when there is no such basket to read."""
        native = self._dtype()
        if native is None:
            return -1
        record = self._branch._tree._reader_record(self._branch.GetName())
        branch = self._branch._tree._reader_branch(self._branch.GetName())
        if record is None or branch is None:
            return -1
        index = _basket_at(record, int(entry))
        if index is None:
            return -1
        starts = record.basket_entry
        first, stop = int(starts[index]), int(starts[index + 1])
        if int(entry) != first:
            return -1  # "Failed to read from full cluster": a basket's entries go whole
        return branch.basket(index), native, stop - first

    def _fill(self, user_buffer: TBuffer, basket: Any, region: bytes, native: Any) -> None:
        """Put a basket's entries in the caller's buffer and leave it on the first of them.

        ROOT hands the caller the basket's own buffer, whose first ``keylen`` bytes are the
        basket's key - which is why the offset the caller's ``GetCurrent`` starts at is that
        many bytes in. The key itself is nothing a reader of the entries looks at, so the
        buffer has its room and no more.
        """
        data = bytes(basket.keylen) + region
        user_buffer.SetBuffer(data, len(data))
        user_buffer.SetBufferOffset(basket.keylen)
        user_buffer._current = native


def _entries(basket: Any, want: int) -> bytes:
    """The bytes of a basket's entries, which its decompressed payload is and nothing else."""
    return bytes(basket.data[:want])


def _dtype_of(typename: str) -> Any:
    """The NumPy type a leaf type name is, or ``None`` for one no entry is read as a number by."""
    code = BULK_TYPES.get(str(typename))
    return None if code is None else np.dtype(code)


def frombuf(target: Any, element: Any) -> None:
    """``frombuf(char *&buf, T *x)``: ``x`` given the number the bytes at ``buf`` hold.

    ROOT's helper reads one number out of a buffer of the file's (big-endian) bytes and
    writes it through the caller's pointer, moving the pointer on; a macro uses it on the
    buffer a bulk read filled without swapping. Here the caller's pointer is the element it
    stands at - the kit hands a slice of the buffer where C++ has an address - so the number
    read out of that element's bytes is written back into it, which is the same in-place
    conversion and leaves the rest of the buffer alone.

    A buffer :meth:`TBulkBranchRead.GetEntriesSerialized` filled already carries the file's
    byte order, so the number an element of it reads as is the number the file wrote and
    there is nothing to convert: a caller deserialising a basket entry by entry made a
    numpy call for every one of them - four, to read one float - where it now makes none.

    A pointer that moves - a message's compressed buffer, which a macro walks from header
    to blocks - takes the bytes from where it stands and advances itself. The element it
    writes is a cell whose ``ctype`` the translator declared the variable with.
    """
    take = getattr(target, "_take_bytes", None)
    if take is not None:
        ctype = str(getattr(element, "ctype", "") or "")
        dtype = CPP_DTYPES.get(ctype)
        if dtype is None:
            raise TypeError(f"frombuf cannot read a value of the type {ctype!r}")
        kind = np.dtype(dtype)
        raw = take(kind.itemsize)
        value = np.frombuffer(raw, dtype=kind.newbyteorder(">"), count=1)[0]
        element.value = value.item()
        return
    del target  # the cursor C++ advances; nothing here moves through a slice
    dtype = getattr(element, "dtype", None)
    if dtype is not None and (dtype.itemsize == 1 or not dtype.isnative):
        # A value of one byte has no byte order to convert, and a buffer whose own order is
        # not this machine's was read through the order it says - so the number an element
        # of either is, is the number the file wrote.
        return
    view = np.asarray(element)
    width = view.dtype
    raw = view[:1].view(np.uint8)
    value = np.frombuffer(raw.tobytes(), dtype=width.newbyteorder(">"), count=1)
    view[:1] = value.astype(width, copy=False)
