"""A cursor over the bytes of a record, counted from wherever ROOT counts from."""

from __future__ import annotations

import struct

__all__ = ["Buffer"]


class Buffer:
    """The bytes of one record, read in ROOT's big-endian order.

    ``origin` is the length of the key in front of the payload, so a cursor
    made from a record counts its positions the way ROOT's own readers do:
    from the start of the key, not of the payload.
    """

    __slots__ = ("data", "origin", "pos")

    def __init__(self, data: bytes, origin: int = 0) -> None:
        self.data = data
        self.origin = origin
        #: Where the next read comes from, counted from the record's start.
        self.pos = origin

    def _take(self, size: int) -> bytes:
        """The next ``size`` bytes, and the cursor moved past them."""
        if self.pos + size > len(self.data):
            raise ValueError(
                f"the record ends at byte {len(self.data)}, where {size} bytes were wanted "
                f"from byte {self.pos}"
            )
        found = self.data[self.pos : self.pos + size]
        self.pos += size
        return found

    def i16(self) -> int:
        return int(struct.unpack(">h", self._take(2))[0])

    def i32(self) -> int:
        return int(struct.unpack(">i", self._take(4))[0])

    def i64(self) -> int:
        return int(struct.unpack(">q", self._take(8))[0])

    def u16(self) -> int:
        return int(struct.unpack(">H", self._take(2))[0])

    def u32(self) -> int:
        return int(struct.unpack(">I", self._take(4))[0])

    def string(self) -> str:
        """A ROOT string: its length as a byte or as a u32 when the first byte is 255."""
        length = self._take(1)[0]
        if length == 255:
            length = self.u32()
        return self._take(length).decode("utf-8", "surrogateescape")

    def skip(self, size: int) -> None:
        self.pos += size
