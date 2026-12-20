"""``ROOT::Internal::RNTupleSerializer``: the bytes an RNTuple's metadata is made of.

Every piece of an RNTuple that is not a page - the header and the footer that describe
the schema, the page lists that say where each cluster's pages lie, the locators and
envelope links that point at them - is written little-endian, in frames that declare
their own length, and sealed with an XXH3-64. ROOT's own unit test asks the serialiser
for each piece of that format on its own, byte by byte, and then for the pieces a
descriptor made by hand turns into; this module is those functions under ROOT's names.

Two conventions run through it. A function handed no buffer only *counts*, which is how
a caller asks how much room a piece needs before writing it, and every one of them
reports the number of bytes it wrote or counted. And a buffer here is whatever a macro
hands a ``void *``: the memory of a C array, or a translated struct's fields, which
Python copies in and out around the call because they are attributes rather than bytes.
"""

from __future__ import annotations

import struct
from typing import Any

import numpy as np

from ...rntuple.checksum import checksum as _checksum
from .model import ENTupleColumnType, _RValueError

#: ``ENTupleStructure``'s on-disk numbers: what a field's value is made of.
_ON_DISK_STRUCTURES = {1: 0x00, 2: 0x01, 3: 0x02, 4: 0x03, 5: 0x04}
_STRUCTURES = {value: key for key, value in _ON_DISK_STRUCTURES.items()}

#: ``ENTupleColumnType``'s on-disk numbers, and back. Zero is ``kBit``; there is no
#: ``0x17``, and ``0x99`` is the type a future ROOT may write, which is refused here.
_ON_DISK_COLUMN_TYPES = {
    ENTupleColumnType.kBit: 0x00,
    ENTupleColumnType.kByte: 0x01,
    ENTupleColumnType.kChar: 0x02,
    ENTupleColumnType.kInt8: 0x03,
    ENTupleColumnType.kUInt8: 0x04,
    ENTupleColumnType.kInt16: 0x05,
    ENTupleColumnType.kUInt16: 0x06,
    ENTupleColumnType.kInt32: 0x07,
    ENTupleColumnType.kUInt32: 0x08,
    ENTupleColumnType.kInt64: 0x09,
    ENTupleColumnType.kUInt64: 0x0A,
    ENTupleColumnType.kReal16: 0x0B,
    ENTupleColumnType.kReal32: 0x0C,
    ENTupleColumnType.kReal64: 0x0D,
    ENTupleColumnType.kIndex32: 0x0E,
    ENTupleColumnType.kIndex64: 0x0F,
    ENTupleColumnType.kSwitch: 0x10,
    ENTupleColumnType.kSplitInt16: 0x11,
    ENTupleColumnType.kSplitUInt16: 0x12,
    ENTupleColumnType.kSplitInt32: 0x13,
    ENTupleColumnType.kSplitUInt32: 0x14,
    ENTupleColumnType.kSplitInt64: 0x15,
    ENTupleColumnType.kSplitUInt64: 0x16,
    ENTupleColumnType.kSplitReal32: 0x18,
    ENTupleColumnType.kSplitReal64: 0x19,
    ENTupleColumnType.kSplitIndex32: 0x1A,
    ENTupleColumnType.kSplitIndex64: 0x1B,
    ENTupleColumnType.kReal32Trunc: 0x1C,
    ENTupleColumnType.kReal32Quant: 0x1D,
}
_COLUMN_TYPES = {value: key for key, value in _ON_DISK_COLUMN_TYPES.items()}

#: What an envelope's first word keeps: its type in the low sixteen bits, its length in
#: the forty-eight above them, and the XXH3 that follows the payload.
_TYPE_MASK, _SIZE_SHIFT, _POSTSCRIPT = 0xFFFF, 16, 8

#: A frame's preamble is a signed length - negated for a list frame - and a list's item
#: count: as many bytes as these, at least.
_RECORD_PREAMBLE, _COUNT = 8, 4

#: The C++ types a struct's field is laid out as, and its width and format on disk.
_LAYOUTS = {
    "std::uint8_t": ("<B", 1), "unsigned char": ("<B", 1), "char": ("<b", 1),
    "std::int8_t": ("<b", 1), "std::uint16_t": ("<H", 2), "unsigned short": ("<H", 2),
    "std::int16_t": ("<h", 2), "short": ("<h", 2), "std::uint32_t": ("<I", 4),
    "unsigned int": ("<I", 4), "std::int32_t": ("<i", 4), "int": ("<i", 4),
    "std::uint64_t": ("<Q", 8), "unsigned long": ("<Q", 8), "unsigned long long": ("<Q", 8),
    "std::int64_t": ("<q", 8), "long": ("<q", 8), "long long": ("<q", 8),
    "float": ("<f", 4), "double": ("<d", 8), "std::float16_t": ("<e", 2),
}  # fmt: skip


def _refusal(why: str) -> _RValueError:
    return _RValueError(why)


def _fields(record: Any) -> list[tuple[str, str, int]]:
    """A translated struct's fields: each one's name, C++ type and byte offset."""
    return [
        (name, ctype, int(record._cxx_offsets_[name]))
        for name, ctype, _default, _array in record._cxx_layout_[2]
    ]


def _packed(record: Any) -> bytearray:
    """A translated struct's memory as the bytes C would have, little-endian.

    A struct handed to a serialiser is written through by where its fields lie - ROOT's
    own test passes ``&testEnvelope`` and then reads ``testEnvelope.xxhash3`` back - so
    the fields are laid out at their offsets before the call and read back after it.
    """
    raw = bytearray(int(record._cxx_size_))
    for name, ctype, offset in _fields(record):
        known = _LAYOUTS.get(ctype)
        if known is None:
            raise _refusal(f"a {ctype} field of a struct is not something this serializer lays out")
        form, width = known
        struct.pack_into(form, raw, offset, getattr(record, name))
        del width
    return raw


def _unpacked(record: Any, raw: bytes | bytearray) -> None:
    """The struct's fields read back out of the bytes a serialiser wrote into them."""
    for name, ctype, offset in _fields(record):
        form, _width = _LAYOUTS[ctype]
        setattr(record, name, struct.unpack_from(form, raw, offset)[0])


class _Memory:
    """The bytes behind a buffer a serialiser is handed, or none for a null pointer.

    Three things arrive here as a ``void *``: the translated ``char[n]``/``unsigned char[n]``
    of a test's array, the fields of a struct passed by address, and ``nullptr``, which
    asks for a size and writes nothing.
    """

    __slots__ = ("buf", "_record", "_raw")

    def __init__(self, where: Any) -> None:
        self._record, self._raw = None, None
        if isinstance(where, _Memory):
            self.buf, self._record, self._raw = where.buf, where._record, where._raw
        elif where is None:
            self.buf: memoryview | None = None
        elif isinstance(where, np.ndarray):
            self.buf = memoryview(where).cast("B")
        elif isinstance(where, (bytes, bytearray, memoryview)):
            # Text read out of a buffer, which a deserialiser walks over; a write into the
            # bytes of a string is refused by Python, where C would be undefined.
            self.buf = memoryview(where)
        elif isinstance(where, (str, int)):
            raise _refusal(
                "a serialiser writes into memory a macro hands it by pointer, not into text or "
                "a number"
            )
        elif hasattr(where, "_cxx_layout_"):
            self._record = where
            self._raw = _packed(where)
            self.buf = memoryview(self._raw)
        else:
            raise _refusal(
                f"a {type(where).__name__} is not memory a serialiser can write into"
            )

    def read(self, offset: int, size: int, bufsize: int | None = None) -> bytes:
        """``size`` bytes at ``offset``, refusing to step past ``bufsize`` when one is given."""
        if bufsize is not None and bufsize < size:
            raise _refusal("too short buffer")
        if self.buf is None:
            raise _refusal("too short buffer")
        found = bytes(self.buf[offset : offset + size])
        if len(found) != size:
            raise _refusal("too short buffer")
        return found

    def write(self, offset: int, data: bytes) -> None:
        if self.buf is None:
            return
        if offset + len(data) > len(self.buf):
            raise _refusal(
                f"a serialiser wrote {offset + len(data)} bytes into a buffer of {len(self.buf)}"
            )
        self.buf[offset : offset + len(data)] = data

    def whole(self) -> bytes:
        return b"" if self.buf is None else bytes(self.buf)

    def flush(self) -> None:
        """A struct's fields, given back what the serialiser wrote into its memory."""
        if self._record is not None:
            assert self._raw is not None
            _unpacked(self._record, self._raw)


class _Out:
    """Where a serialiser writes: a buffer and how far into it writing has gone.

    Handed no buffer it only counts, which is how ROOT's callers ask how much room a
    piece needs before writing it.
    """

    __slots__ = ("memory", "pos")

    def __init__(self, where: Any = None) -> None:
        self.memory = _Memory(where) if not isinstance(where, _Memory) else where
        self.pos = 0

    def put(self, data: bytes) -> int:
        self.memory.write(self.pos, data)
        self.pos += len(data)
        return len(data)

    def u16(self, value: Any) -> int:
        return self.put(struct.pack("<H", int(value) & 0xFFFF))

    def u32(self, value: Any) -> int:
        return self.put(struct.pack("<I", int(value) & 0xFFFFFFFF))

    def u64(self, value: Any) -> int:
        return self.put(struct.pack("<Q", int(value) & 0xFFFFFFFFFFFFFFFF))

    def i32(self, value: Any) -> int:
        return self.put(struct.pack("<i", int(value)))

    def i64(self, value: Any) -> int:
        return self.put(struct.pack("<q", int(value)))

    def text(self, value: Any) -> int:
        raw = str(value).encode("utf-8", "surrogateescape")
        return self.u32(len(raw)) + self.put(raw)

    def patch_i64(self, offset: int, value: Any) -> None:
        """A frame's length, once its contents were written and are known."""
        self.memory.write(offset, struct.pack("<q", int(value)))

    def frame_record(self) -> int:
        """A record frame's preamble: a length that is a positive number of bytes."""
        mark = self.pos
        self.i64(0)
        return mark

    def frame_list(self, count: Any) -> int:
        mark = self.pos
        self.i64(0)
        self.u32(count)
        return mark

    def close(self, mark: int, listed: bool = False) -> int:
        """Fill in a frame's length, and answer what the frame took."""
        size = self.pos - mark
        if size < _RECORD_PREAMBLE or (listed and size < _RECORD_PREAMBLE + _COUNT):
            raise _refusal(f"frame too short: {size}")
        self.patch_i64(mark, -size if listed else size)
        return size


def _slot(slot: Any) -> Any:
    """The reference a deserialiser writes a number through: a cell, when the translator
    made one for the macro's variable, which is what a ``T &`` argument is here."""
    if hasattr(slot, "value"):
        return slot
    return None


def _write_number(slot: Any, value: Any) -> None:
    held = _slot(slot)
    if held is not None:
        held.value = value


# --- the numbers of the format -------------------------------------------------------


def SerializeInt16(value: Any, buffer: Any) -> int:
    return _Out(buffer).put(struct.pack("<h", int(value)))


def DeserializeInt16(buffer: Any, value: Any) -> int:
    _write_number(value, struct.unpack("<h", _Memory(buffer).read(0, 2))[0])
    return 2


def SerializeUInt16(value: Any, buffer: Any) -> int:
    return _Out(buffer).u16(value)


def DeserializeUInt16(buffer: Any, value: Any) -> int:
    _write_number(value, struct.unpack("<H", _Memory(buffer).read(0, 2))[0])
    return 2


def SerializeInt32(value: Any, buffer: Any) -> int:
    return _Out(buffer).i32(value)


def DeserializeInt32(buffer: Any, value: Any) -> int:
    _write_number(value, struct.unpack("<i", _Memory(buffer).read(0, 4))[0])
    return 4


def SerializeUInt32(value: Any, buffer: Any) -> int:
    return _Out(buffer).u32(value)


def DeserializeUInt32(buffer: Any, value: Any) -> int:
    _write_number(value, struct.unpack("<I", _Memory(buffer).read(0, 4))[0])
    return 4


def SerializeInt64(value: Any, buffer: Any) -> int:
    return _Out(buffer).i64(value)


def DeserializeInt64(buffer: Any, value: Any) -> int:
    _write_number(value, struct.unpack("<q", _Memory(buffer).read(0, 8))[0])
    return 8


def SerializeUInt64(value: Any, buffer: Any) -> int:
    return _Out(buffer).u64(value)


def DeserializeUInt64(buffer: Any, value: Any) -> int:
    _write_number(value, struct.unpack("<Q", _Memory(buffer).read(0, 8))[0])
    return 8


def SerializeString(value: Any, buffer: Any) -> int:
    """A string: its length as a 32-bit number, then its bytes, with no terminator."""
    out = _Out(buffer)
    raw = str(value).encode("utf-8", "surrogateescape")
    return out.u32(len(raw)) + out.put(raw)


def DeserializeString(buffer: Any, bufsize: Any, value: Any) -> Any:
    """``DeserializeString(buffer, size, string)``: the string's text, which a string
    argument holds in place, and how many bytes were read."""
    from .model import RResult

    if int(bufsize) < 4:
        return RResult(error="string buffer too short")
    raw = bytes(_Memory(buffer).read(0, min(4, int(bufsize))))
    length = struct.unpack("<I", raw)[0]
    if int(bufsize) - 4 < length:
        return RResult(error="string buffer too short")
    text = _Memory(buffer).read(4, length)
    if hasattr(value, "assign"):
        value.assign(text.decode("utf-8", "surrogateescape"))
    elif hasattr(value, "value"):
        value.value = text.decode("utf-8", "surrogateescape")
    return RResult(4 + length)


def SerializeColumnType(kind: Any, buffer: Any) -> Any:
    from .model import RResult

    on_disk = _ON_DISK_COLUMN_TYPES.get(int(kind))
    if on_disk is None:
        # ROOT's caller does not take the result of a *writing* call - a size it did not
        # ask for - so a refusal here is a throw, as discarding ROOT's RResult is there.
        raise _refusal("unexpected column type")
    return RResult(SerializeUInt16(on_disk, buffer))


def DeserializeColumnType(buffer: Any, kind: Any) -> Any:
    from .model import RResult

    on_disk = struct.unpack("<H", _Memory(buffer).read(0, 2))[0]
    _write_number(kind, _COLUMN_TYPES.get(on_disk, ENTupleColumnType.kUnknown))
    return RResult(2)


def SerializeFieldStructure(structure: Any, buffer: Any) -> Any:
    """``SerializeFieldStructure(structure, buffer)``: what a field's value is made of.

    ``kUnknown`` and ``kInvalid`` are what a *file* may hold - a structure newer than this
    ROOT - and neither can be written, which is the one refusal here.
    """
    from .model import RResult

    on_disk = _ON_DISK_STRUCTURES.get(int(structure))
    if on_disk is None:
        raise _refusal("unexpected field structure type")
    return RResult(SerializeUInt16(on_disk, buffer))


def DeserializeFieldStructure(buffer: Any, structure: Any) -> Any:
    from .model import RResult

    on_disk = struct.unpack("<H", _Memory(buffer).read(0, 2))[0]
    #: ``ENTupleStructure.kUnknown``: a structure a newer ROOT wrote, which a reader keeps
    #: as an unknown rather than refusing the field it describes.
    _write_number(structure, _STRUCTURES.get(on_disk, 6))
    return RResult(2)


def SerializeExtraTypeInfoId(kind: Any, buffer: Any) -> Any:
    from .model import RResult

    if int(kind) != EExtraTypeInfoIds.kStreamerInfo:
        raise _refusal("unexpected extra type info id")
    return RResult(SerializeUInt32(0x00, buffer))


def DeserializeExtraTypeInfoId(buffer: Any, kind: Any) -> Any:
    from .model import RResult

    on_disk = struct.unpack("<I", _Memory(buffer).read(0, 4))[0]
    _write_number(
        kind, EExtraTypeInfoIds.kStreamerInfo if on_disk == 0x00 else EExtraTypeInfoIds.kInvalid
    )
    return RResult(4)


# --- envelopes and frames ------------------------------------------------------------


def SerializeXxHash3(data: Any, length: Any, xxhash3: Any = None, buffer: Any = None) -> int:
    """``SerializeXxHash3(data, length, hash, where)``: the checksum of ``length`` bytes,
    and the eight bytes it takes where one is given."""
    if isinstance(xxhash3, (bytes, bytearray, np.ndarray)) and buffer is None:
        xxhash3, buffer = None, xxhash3
    found = _checksum(bytes(_Memory(data).read(0, int(length))))
    _write_number(xxhash3, found)
    _Out(buffer).u64(found)
    return 8


def _verify_xxhash3(memory: _Memory, length: int, xxhash3: Any = None) -> None:
    """The XXH3 at ``length`` against the bytes before it, in ROOT's words when they differ."""
    found = _checksum(memory.read(0, length))
    held = struct.unpack("<Q", memory.read(length, _POSTSCRIPT))[0]
    _write_number(xxhash3, held)
    if held != found:
        raise _refusal("XxHash-3 checksum mismatch")


def SerializeEnvelopePreamble(kind: Any, buffer: Any) -> int:
    return _Out(buffer).u64(kind)


def SerializeEnvelopePostscript(envelope: Any, size: Any, xxhash3: Any = None) -> Any:
    """``SerializeEnvelopePostscript(envelope, size[, hash])``: seal ``size`` bytes of an
    envelope - its type and, now that it is written, its length - and then its XXH3."""
    from .model import RResult

    if int(size) < 8:
        return RResult(error="envelope size too small")
    if int(size) >= 1 << 48:
        return RResult(error="envelope size too big")
    total = int(size) + _POSTSCRIPT
    if envelope is not None:
        memory = _Memory(envelope)
        word = struct.unpack("<Q", memory.read(0, 8))[0]
        memory.write(0, struct.pack("<Q", word | (total << _SIZE_SHIFT)))
        found = _checksum(memory.read(0, int(size)))
        _write_number(xxhash3, found)
        memory.write(int(size), struct.pack("<Q", found))
        memory.flush()
    elif xxhash3 is not None:
        _write_number(xxhash3, 0)
    return RResult(_POSTSCRIPT)


def DeserializeEnvelope(buffer: Any, bufsize: Any, expected: Any, xxhash3: Any = None) -> Any:
    """``DeserializeEnvelope(buffer, size, type[, hash])``: check an envelope is the kind it
    should be and whole, and answer how many bytes of it were read."""
    from .model import RResult

    if int(bufsize) < 2 * _POSTSCRIPT:
        return RResult(error="invalid envelope buffer, too short")
    memory = _Memory(buffer)
    word = struct.unpack("<Q", memory.read(0, 8))[0]
    kind = word & _TYPE_MASK
    if kind != int(expected):
        return RResult(error=f"envelope type mismatch: expected {int(expected)}, found {kind}")
    size = word >> _SIZE_SHIFT
    if int(bufsize) < size:
        return RResult(error="envelope buffer size too small")
    if size < 2 * _POSTSCRIPT:
        return RResult(error="invalid envelope, too short")
    try:
        _verify_xxhash3(memory, size - _POSTSCRIPT, xxhash3)
    except _RValueError as why:
        return RResult(error=str(why))
    return RResult(_POSTSCRIPT)


def SerializeRecordFramePreamble(buffer: Any) -> int:
    """A record frame's preamble: a length, positive once its contents are written."""
    return _Out(buffer).i64(1)


def SerializeListFramePreamble(count: Any, buffer: Any) -> int:
    """A list frame's preamble: the same length, negative, then how many items it holds."""
    out = _Out(buffer)
    return out.i64(-1) + out.u32(count)


def SerializeFramePostscript(frame: Any, size: Any) -> Any:
    """``SerializeFramePostscript(frame, size)``: the frame's length, signed by its kind."""
    from .model import RResult

    if int(size) < _RECORD_PREAMBLE:
        raise _refusal(f"frame too short: {int(size)}")
    if frame is not None:
        memory = _Memory(frame)
        marker = struct.unpack("<q", memory.read(0, _RECORD_PREAMBLE))[0]
        if marker < 0 and int(size) < _RECORD_PREAMBLE + _COUNT:
            raise _refusal(f"frame too short: {int(size)}")
        memory.write(0, struct.pack("<q", marker * int(size)))
        memory.flush()
    return RResult(0)


def DeserializeFrameHeader(buffer: Any, bufsize: Any, size: Any, nitems: Any = None) -> Any:
    """``DeserializeFrameHeader(buffer, size, frameSize[, nitems])``: how long a frame is,
    how many items a list frame holds, and how many bytes its preamble takes."""
    from .model import RResult

    memory = _Memory(buffer)
    if int(bufsize) < _RECORD_PREAMBLE:
        return RResult(error="frame too short")
    marker = struct.unpack("<q", memory.read(0, _RECORD_PREAMBLE))[0]
    taken = _RECORD_PREAMBLE
    if marker >= 0:
        _write_number(nitems, 1)
        frame = marker
    else:
        if int(bufsize) < taken + _COUNT:
            return RResult(error="frame too short")
        _write_number(nitems, struct.unpack("<I", memory.read(taken, _COUNT))[0])
        taken += _COUNT
        frame = -marker
    if frame < taken:
        return RResult(error="corrupt frame size")
    if int(bufsize) < frame:
        return RResult(error="frame too short")
    _write_number(size, frame)
    return RResult(taken)


def SerializeFeatureFlags(flags: Any, buffer: Any) -> Any:
    """The feature flags: a word each, every one but the last marked by its top bit."""
    from .model import RResult

    held = [int(flag) for flag in flags]
    if not held:
        return RResult(SerializeUInt64(0, buffer))
    for flag in held:
        if flag & (1 << 63):
            raise _refusal("feature flag out of bounds")
    out = _Out(buffer)
    for at, flag in enumerate(held):
        last = at == len(held) - 1
        out.u64(flag if last else flag | (1 << 63))
    return RResult(len(held) * 8)


def DeserializeFeatureFlags(buffer: Any, bufsize: Any, flags: Any) -> Any:
    from .model import RResult

    memory = _Memory(buffer)
    found, taken = [], 0
    while True:
        if int(bufsize) < taken + 8:
            return RResult(error="feature flag buffer too short")
        word = struct.unpack("<Q", memory.read(taken, 8))[0]
        taken += 8
        found.append(word & ~(1 << 63))
        if not word & (1 << 63):
            break
    if hasattr(flags, "clear"):
        flags.clear()
    for word in found:
        if hasattr(flags, "emplace_back"):
            flags.emplace_back(word)
        else:
            flags.append(word)
    return RResult(taken)


def _locator(locator: Any, out: _Out) -> int:
    """A locator written into ``out``: twelve bytes for a small file locator, else a head
    that names the kind and the length, and the payload after it."""
    from .descriptor import RNTupleLocatorObject64

    if int(locator.GetType()) > locator.kLastSerializableType:
        raise _refusal("locator is not serializable")
    small = (
        int(locator.GetType()) == locator.kTypeFile
        and int(locator.GetNBytesOnStorage()) <= 2**31 - 1
    )
    if small:
        return out.u32(locator.GetNBytesOnStorage()) + out.u64(
            locator.GetPosition["std::uint64_t"]()
        )
    if int(locator.GetType()) == locator.kTypeFile:
        kind = 0x01
    elif int(locator.GetType()) == locator.kTypeDAOS:
        kind = 0x02
    else:
        raise _refusal("locator has unknown type")
    mark = out.pos
    out.i32(0)  # the head, which says how long the payload is once it is written
    if kind == 0x01:
        payload = out.u64(locator.GetNBytesOnStorage())
        payload += out.u64(locator.GetPosition["std::uint64_t"]())
    else:
        inside = locator.GetPosition["ROOT::RNTupleLocatorObject64"]()
        if not isinstance(inside, RNTupleLocatorObject64):
            raise _refusal("a DAOS locator's position is an object, not a number")
        wide = int(locator.GetNBytesOnStorage()) > 2**32 - 1
        payload = out.u64(locator.GetNBytesOnStorage()) if wide else out.u32(
            locator.GetNBytesOnStorage()
        )
        payload += out.u64(inside.GetLocation())
    head = 4 + payload
    head |= int(locator.GetReserved()) << 16
    head |= (kind & 0x7F) << 24
    out.memory.write(mark, struct.pack("<i", -head))
    return 4 + payload


def SerializeLocator(locator: Any, buffer: Any) -> Any:
    """``SerializeLocator(locator, buffer)``: where a piece lies, in twelve bytes when its
    size fits a 32-bit number, else in a word that names its kind and its own length."""
    from .model import RResult

    return RResult(_locator(locator, _Out(buffer)))


def DeserializeLocator(buffer: Any, bufsize: Any, locator: Any) -> Any:
    from .descriptor import RNTupleLocatorObject64
    from .model import RResult

    if int(bufsize) < 4:
        return RResult(error="too short locator")
    memory = _Memory(buffer)
    head = struct.unpack("<i", memory.read(0, 4))[0]
    if head >= 0:
        if int(bufsize) < 4 + 8:
            return RResult(error="too short locator")
        locator.SetType(locator.kTypeFile)
        locator.SetNBytesOnStorage(head)
        locator.SetPosition(struct.unpack("<Q", memory.read(4, 8))[0])
        return RResult(12)
    head = -head
    kind = head >> 24
    payload = (head & 0xFFFF) - 4
    if int(bufsize) - 4 < payload:
        return RResult(error="too short locator")
    locator.SetReserved((head >> 16) & 0xFF)
    if kind == 0x01:
        locator.SetType(locator.kTypeFile)
        locator.SetNBytesOnStorage(struct.unpack("<Q", memory.read(4, 8))[0])
        locator.SetPosition(struct.unpack("<Q", memory.read(12, 8))[0])
    elif kind == 0x02:
        locator.SetType(locator.kTypeDAOS)
        if payload == 12:
            locator.SetNBytesOnStorage(struct.unpack("<I", memory.read(4, 4))[0])
            location = struct.unpack("<Q", memory.read(8, 8))[0]
        elif payload == 16:
            locator.SetNBytesOnStorage(struct.unpack("<Q", memory.read(4, 8))[0])
            location = struct.unpack("<Q", memory.read(12, 8))[0]
        else:
            return RResult(error=f"invalid DAOS locator payload size: {payload}")
        locator.SetPosition(RNTupleLocatorObject64(location))
    else:
        locator.SetType(locator.kTypeUnknown)
    return RResult(4 + payload)


class REnvelopeLink:
    """``RNTupleSerializer::REnvelopeLink``: a piece's length once unpacked, and where the
    block that holds it lies."""

    def __init__(self) -> None:
        from .descriptor import RNTupleLocator

        self.fLength = 0
        self.fLocator = RNTupleLocator()

    def __repr__(self) -> str:
        return f"<REnvelopeLink {self.fLength} bytes, {self.fLocator!r}>"


def _envelope_link(link: Any, out: _Out) -> int:
    return out.u64(link.fLength) + _locator(link.fLocator, out)


def SerializeEnvelopeLink(link: Any, buffer: Any) -> Any:
    from .model import RResult

    return RResult(_envelope_link(link, _Out(buffer)))


def DeserializeEnvelopeLink(buffer: Any, bufsize: Any, link: Any) -> Any:
    from .model import RResult

    if int(bufsize) < 8:
        return RResult(error="too short envelope link")
    memory = _Memory(buffer)
    link.fLength = struct.unpack("<Q", memory.read(0, 8))[0]
    found = DeserializeLocator(memory.read(8, int(bufsize) - 8), int(bufsize) - 8, link.fLocator)
    if not found:
        return found
    return RResult(8 + found.Unwrap())


class RClusterSummary:
    """``RNTupleSerializer::RClusterSummary``: a cluster's first entry, how many it holds
    and the flags a file keeps above them."""

    def __init__(self) -> None:
        self.fFirstEntry = 0
        self.fNEntries = 0
        self.fFlags = 0

    def __repr__(self) -> str:
        return (
            f"<RClusterSummary {self.fNEntries} entries from {self.fFirstEntry}, "
            f"flags {self.fFlags:#x}>"
        )


def SerializeClusterSummary(summary: Any, buffer: Any) -> Any:
    from .model import RResult

    if int(summary.fNEntries) >= 1 << 56:
        raise _refusal("number of entries in cluster exceeds maximum of 2^56")
    out = _Out(buffer)
    mark = out.frame_record()
    out.u64(summary.fFirstEntry)
    out.u64((int(summary.fFlags) << 56) | int(summary.fNEntries))
    return RResult(out.close(mark))


def DeserializeClusterSummary(buffer: Any, bufsize: Any, summary: Any) -> Any:
    from .model import RResult

    memory = _Memory(buffer)
    size = _Number()
    found = DeserializeFrameHeader(memory, bufsize, size)
    if not found:
        return found
    taken, frame = found.Unwrap(), size.value
    if frame - taken < 2 * 8:
        return RResult(error="too short cluster summary")
    first = struct.unpack("<Q", memory.read(taken, 8))[0]
    both = struct.unpack("<Q", memory.read(taken + 8, 8))[0]
    flags = both >> 56
    if flags & 0x01:
        return RResult(
            error="sharded cluster flag set in cluster summary; "
            "sharded clusters are currently unsupported."
        )
    summary.fFirstEntry = first
    summary.fNEntries = both & ((1 << 56) - 1)
    summary.fFlags = flags
    return RResult(frame)


class RClusterGroup:
    """``RNTupleSerializer::RClusterGroup``: the clusters one page list describes."""

    def __init__(self) -> None:
        self.fMinEntry = 0
        self.fEntrySpan = 0
        self.fNClusters = 0
        self.fPageListEnvelopeLink = REnvelopeLink()

    def __repr__(self) -> str:
        return f"<RClusterGroup {self.fNClusters} clusters from entry {self.fMinEntry}>"


def SerializeClusterGroup(group: Any, buffer: Any) -> Any:
    from .model import RResult

    out = _Out(buffer)
    mark = out.frame_record()
    out.u64(group.fMinEntry)
    out.u64(group.fEntrySpan)
    out.u32(group.fNClusters)
    _envelope_link(group.fPageListEnvelopeLink, out)
    return RResult(out.close(mark))


def DeserializeClusterGroup(buffer: Any, bufsize: Any, group: Any) -> Any:
    from .model import RResult

    memory = _Memory(buffer)
    size = _Number()
    found = DeserializeFrameHeader(memory, bufsize, size)
    if not found:
        return found
    taken, frame = found.Unwrap(), size.value
    if frame - taken < 4 + 2 * 8:
        return RResult(error="too short cluster group")
    group.fMinEntry = struct.unpack("<Q", memory.read(taken, 8))[0]
    group.fEntrySpan = struct.unpack("<Q", memory.read(taken + 8, 8))[0]
    group.fNClusters = struct.unpack("<I", memory.read(taken + 16, 4))[0]
    rest = memory.read(taken + 20, frame - taken - 20)
    link = DeserializeEnvelopeLink(rest, frame - taken - 20, group.fPageListEnvelopeLink)
    if not link:
        return link
    return RResult(frame)


class _Number:
    """A number a deserialiser writes back for the count it read, in place of a macro's
    variable: ROOT's deserialisers take their results by reference."""

    __slots__ = ("value",)

    def __init__(self) -> None:
        self.value = 0


class EExtraTypeInfoIds:
    """``ROOT::EExtraTypeInfoIds``: what a field's extra type information is, as a file says.

    Six ROOT keeps only one kind on disk - a class's streamer info - and ``kInvalid`` is
    what a file that names a kind this ROOT does not know reads back as.
    """

    kInvalid = 0
    kStreamerInfo = 1
    kMax = 2


class EDescriptorDeserializeMode:
    """``RNTupleSerializer::EDescriptorDeserializeMode``: whether a page list being read is
    one this process will read from, or one whose pages are only described."""

    kForReading = 0
    kForInspection = 1


def _swapped(width: int) -> Any:
    """``RByteSwap<N>::bswap``: a number of that width with its bytes the other way round."""

    def swap(value: Any) -> int:
        return int.from_bytes(int(value).to_bytes(width, "little"), "big")

    return swap


class _Bswap:
    """``RByteSwap<N>::bswap`` reached by its width, as a template's member is."""

    def __getitem__(self, width: Any) -> Any:
        return _swapped(int(width))


class RByteSwap:
    """``RByteSwap<N>::bswap(value)``: the same number with its bytes the other way round.

    ROOT writes a big-endian anchor when it runs on a big-endian machine; a test that
    builds one by hand asks for the swap explicitly, whatever the machine is.
    """

    bswap = _Bswap()


class RNTupleSerializer:
    """``ROOT::Internal::RNTupleSerializer``: the pieces of the RNTuple format, one at a time.

    Every ``Serialize*`` answers the number of bytes it wrote, or would write; every
    ``Deserialize*`` answers how many it read, and hands back why it read none as an
    ``RResult`` where ROOT's caller may ask, or raises where ROOT throws.
    """

    REnvelopeLink = REnvelopeLink
    RClusterSummary = RClusterSummary
    RClusterGroup = RClusterGroup
    EDescriptorDeserializeMode = EDescriptorDeserializeMode

    SerializeInt16 = staticmethod(SerializeInt16)
    DeserializeInt16 = staticmethod(DeserializeInt16)
    SerializeUInt16 = staticmethod(SerializeUInt16)
    DeserializeUInt16 = staticmethod(DeserializeUInt16)
    SerializeInt32 = staticmethod(SerializeInt32)
    DeserializeInt32 = staticmethod(DeserializeInt32)
    SerializeUInt32 = staticmethod(SerializeUInt32)
    DeserializeUInt32 = staticmethod(DeserializeUInt32)
    SerializeInt64 = staticmethod(SerializeInt64)
    DeserializeInt64 = staticmethod(DeserializeInt64)
    SerializeUInt64 = staticmethod(SerializeUInt64)
    DeserializeUInt64 = staticmethod(DeserializeUInt64)
    SerializeString = staticmethod(SerializeString)
    DeserializeString = staticmethod(DeserializeString)
    SerializeColumnType = staticmethod(SerializeColumnType)
    DeserializeColumnType = staticmethod(DeserializeColumnType)
    SerializeFieldStructure = staticmethod(SerializeFieldStructure)
    DeserializeFieldStructure = staticmethod(DeserializeFieldStructure)
    SerializeExtraTypeInfoId = staticmethod(SerializeExtraTypeInfoId)
    DeserializeExtraTypeInfoId = staticmethod(DeserializeExtraTypeInfoId)
    SerializeXxHash3 = staticmethod(SerializeXxHash3)
    SerializeEnvelopePreamble = staticmethod(SerializeEnvelopePreamble)
    SerializeEnvelopePostscript = staticmethod(SerializeEnvelopePostscript)
    DeserializeEnvelope = staticmethod(DeserializeEnvelope)
    SerializeRecordFramePreamble = staticmethod(SerializeRecordFramePreamble)
    SerializeListFramePreamble = staticmethod(SerializeListFramePreamble)
    SerializeFramePostscript = staticmethod(SerializeFramePostscript)
    DeserializeFrameHeader = staticmethod(DeserializeFrameHeader)
    SerializeFeatureFlags = staticmethod(SerializeFeatureFlags)
    DeserializeFeatureFlags = staticmethod(DeserializeFeatureFlags)
    SerializeLocator = staticmethod(SerializeLocator)
    DeserializeLocator = staticmethod(DeserializeLocator)
    SerializeEnvelopeLink = staticmethod(SerializeEnvelopeLink)
    DeserializeEnvelopeLink = staticmethod(DeserializeEnvelopeLink)
    SerializeClusterSummary = staticmethod(SerializeClusterSummary)
    DeserializeClusterSummary = staticmethod(DeserializeClusterSummary)
    SerializeClusterGroup = staticmethod(SerializeClusterGroup)
    DeserializeClusterGroup = staticmethod(DeserializeClusterGroup)
