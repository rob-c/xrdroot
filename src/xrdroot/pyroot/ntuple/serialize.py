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
from pycxx.runtime.objects import held as held
from pycxx.std.containers import std as _std
from pycxx.std.objects import DTYPES as _DTYPES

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


def _pointer_into(where: Any) -> memoryview | None:
    """The memory a pointer into an array addresses: from where it points to the array's end.

    C++ hands a serialiser ``unsigned char *pos = buffer`` as readily as ``buffer``, and the
    bytes it writes are the same ones; a pointer here is the ``ItemRef`` the translator makes
    of ``&buffer[i]``, which keeps the array and the place its key is.
    """
    container = getattr(where, "container", None)
    key = getattr(where, "key", None)
    if not isinstance(container, np.ndarray) or not isinstance(key, int):
        return None
    if not 0 <= key <= container.size:
        raise _refusal(f"a pointer {key} elements into an array of {container.size}")
    return memoryview(container).cast("B")[key * container.itemsize :]


class _Memory:
    """The bytes behind a buffer a serialiser is handed, or none for a null pointer.

    Three things arrive here as a ``void *``: the translated ``char[n]``/``unsigned char[n]``
    of a test's array, the fields of a struct passed by address, and ``nullptr``, which
    asks for a size and writes nothing.
    """

    __slots__ = ("buf", "_record", "_raw")

    def __init__(self, where: Any) -> None:
        self.buf: memoryview | None = None
        self._record, self._raw = None, None
        if isinstance(where, _Memory):
            self.buf, self._record, self._raw = where.buf, where._record, where._raw
        elif where is None:
            self.buf = None
        elif isinstance(where, np.ndarray):
            self.buf = memoryview(where).cast("B")
        elif (pointed := _pointer_into(where)) is not None:
            self.buf = pointed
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
            raise _refusal(f"a {type(where).__name__} is not memory a serialiser can write into")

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
    held = flags.value if hasattr(flags, "value") and isinstance(flags.value, list) else flags
    if hasattr(held, "clear"):
        held.clear()
    for word in found:
        if hasattr(held, "emplace_back"):
            held.emplace_back(word)
        else:
            held.append(word)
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
        payload = (
            out.u64(locator.GetNBytesOnStorage()) if wide else out.u32(locator.GetNBytesOnStorage())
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


# --- the schema, the header, the footer ----------------------------------------------

#: The flags a field's record and a column's record are written with.
kFlagRepetitiveField, kFlagProjectedField = 0x01, 0x02
kFlagHasTypeChecksum, kFlagIsSoACollection = 0x04, 0x08
kFlagDeferredColumn, kFlagHasValueRange = 0x01, 0x02

#: The three envelopes of the format: a file's header, its footer and its page lists.
kEnvelopeTypeHeader, kEnvelopeTypeFooter, kEnvelopeTypePageList = 0x01, 0x02, 0x03

#: The field number ROOT gives the field zero it keeps in memory, which no file holds.
kZeroFieldId = 2**64 - 2

#: The first element index that marks a suppressed column in a page list.
kSuppressedColumnMarker = -(2**63)


class RContext:
    """``RNTupleSerializer::RContext``: the numbers a descriptor's pieces are written with.

    A file numbers its fields, its columns, its clusters and its cluster groups from zero in
    the order they are written, while a descriptor made in memory numbers them as it likes.
    Serialising a header assigns the on-disk numbers and remembers them, so that a footer
    and the page lists written after it can name the same fields and columns by the same
    numbers, and a reader can map them back.
    """

    __slots__ = ("_header_size", "_header_xxhash3", "_to_disk", "_to_memory")

    def __init__(self) -> None:
        self._header_size = 0
        self._header_xxhash3 = 0
        self._to_disk: dict[str, dict[int, int]] = {
            "field": {}, "column": {}, "cluster": {}, "group": {},
        }  # fmt: skip
        self._to_memory: dict[str, list[int]] = {
            "field": [], "column": [], "cluster": [], "group": [],
        }  # fmt: skip

    def SetHeaderSize(self, size: Any) -> None:
        self._header_size = int(size)

    def GetHeaderSize(self) -> int:
        return self._header_size

    def SetHeaderXxHash3(self, value: Any) -> None:
        self._header_xxhash3 = int(value)

    def GetHeaderXxHash3(self) -> int:
        return self._header_xxhash3

    def _map(self, kind: str, mem_id: Any) -> int:
        remembered = self._to_disk[kind]
        key = int(mem_id)
        if key not in remembered:
            remembered[key] = len(self._to_memory[kind])
            self._to_memory[kind].append(key)
        return remembered[key]

    def MapFieldId(self, mem_id: Any) -> int:
        return self._map("field", mem_id)

    def MapPhysicalColumnId(self, mem_id: Any) -> int:
        return self._map("column", mem_id)

    def MapClusterId(self, mem_id: Any) -> int:
        """A cluster gets a new on-disk number every time it is mapped, as ROOT's does."""
        on_disk = len(self._to_memory["cluster"])
        self._to_disk["cluster"][int(mem_id)] = on_disk
        self._to_memory["cluster"].append(int(mem_id))
        return on_disk

    def MapClusterGroupId(self, mem_id: Any) -> int:
        on_disk = len(self._to_memory["group"])
        self._to_disk["group"][int(mem_id)] = on_disk
        self._to_memory["group"].append(int(mem_id))
        return on_disk

    def GetOnDiskFieldId(self, mem_id: Any) -> int:
        return self._to_disk["field"][int(mem_id)]

    def GetOnDiskColumnId(self, mem_id: Any) -> int:
        return self._to_disk["column"][int(mem_id)]

    def GetOnDiskClusterId(self, mem_id: Any) -> int:
        return self._to_disk["cluster"][int(mem_id)]

    def GetOnDiskClusterGroupId(self, mem_id: Any) -> int:
        return self._to_disk["group"][int(mem_id)]

    def GetMemFieldId(self, on_disk: Any) -> int:
        return self._to_memory["field"][int(on_disk)]

    def GetMemColumnId(self, on_disk: Any) -> int:
        return self._to_memory["column"][int(on_disk)]

    def GetMemClusterId(self, on_disk: Any) -> int:
        return self._to_memory["cluster"][int(on_disk)]

    def GetMemClusterGroupId(self, on_disk: Any) -> int:
        return self._to_memory["group"][int(on_disk)]

    def GetOnDiskFieldList(self) -> list[int]:
        """The in-memory field of each on-disk number, in that order."""
        return list(self._to_memory["field"])

    def MapSchema(self, desc: Any, for_header_extension: bool = False) -> None:
        """Assign on-disk numbers to the fields and columns of a schema, or of its extension."""
        extension = desc.GetHeaderExtension()
        if for_header_extension and extension is not None:
            self._map_fields(desc, list(extension.GetTopMostFields(desc)))
            for logical in extension.GetExtendedColumnRepresentations():
                self._map_column(desc.GetColumnDescriptor(logical))
            return
        roots = [desc.GetFieldZeroId()] if not for_header_extension else []
        self._map_fields(desc, roots)

    def _map_fields(self, desc: Any, roots: list[Any]) -> None:
        """Map every field under ``roots`` in depth-first order, then their physical columns."""
        fields = _depth_first(desc, roots)
        for field in fields:
            self.MapFieldId(field.GetId())
        for field in fields:
            for column in desc.GetColumnIterable(field):
                self._map_column(column)

    def _map_column(self, column: Any) -> None:
        """Assign an on-disk id to a stored physical column, skipping alias columns."""
        if not column.IsAliasColumn():
            self.MapPhysicalColumnId(column.GetPhysicalId())


def _depth_first(desc: Any, roots: Any) -> list[Any]:
    """Every field under ``roots`` that holds a value, in the order ROOT walks them.

    ROOT walks a schema with a queue whose front is the field just visited and whose
    children are pushed in front of what is left: a field, then its whole subtree, then its
    next sibling - which is the order a header writes its fields in.
    """
    zero = desc.GetFieldZeroId()
    queue = list(roots)
    found: list[Any] = []
    while queue:
        field_id = queue.pop(0)
        if int(field_id) != int(zero):
            found.append(desc.GetFieldDescriptor(field_id))
        queue[0:0] = [child.GetId() for child in desc.GetFieldIterable(field_id)]
    return found


def _field_record(field: Any, parent: Any, source: Any, out: _Out) -> int:
    """One field's record: what it is called, what it is made of, and which field holds it."""
    mark = out.frame_record()
    out.u32(field.GetFieldVersion())
    out.u32(field.GetTypeVersion())
    out.u32(parent)
    _structure(field.GetStructure(), out)
    flags = 0
    if int(field.GetNRepetitions()) > 0:
        flags |= kFlagRepetitiveField
    if field.IsProjectedField():
        flags |= kFlagProjectedField
    if field.GetTypeChecksum() is not None:
        flags |= kFlagHasTypeChecksum
    if field.IsSoACollection():
        flags |= kFlagIsSoACollection
    out.u16(flags)
    out.text(field.GetFieldName()) + out.text(field.GetTypeName())
    out.text(field.GetTypeAlias()) + out.text(field.GetFieldDescription())
    if flags & kFlagRepetitiveField:
        out.u64(field.GetNRepetitions())
    if flags & kFlagProjectedField:
        out.u32(source)
    if flags & kFlagHasTypeChecksum:
        out.u32(field.GetTypeChecksum())
    return out.close(mark)


def _structure(structure: Any, out: _Out) -> None:
    """A field's structure as a file numbers it."""
    on_disk = _ON_DISK_STRUCTURES.get(int(structure))
    if on_disk is None:
        raise _refusal("unexpected field structure type")
    out.u16(on_disk)


def _field_list(desc: Any, field_list: Any, first_on_disk: int, context: RContext,
                out: _Out) -> int:  # fmt: skip
    """The fields of a schema, each with the on-disk number of the field that holds it."""
    zero = desc.GetFieldZeroId()
    on_disk = first_on_disk
    for field_id in field_list:
        field = desc.GetFieldDescriptor(field_id)
        parent = (
            on_disk
            if int(field.GetParentId()) == int(zero)
            else (context.GetOnDiskFieldId(field.GetParentId()))
        )
        source = context.GetOnDiskFieldId(field.GetProjectionSourceId()) if (
            field.IsProjectedField()
        ) else _INVALID  # fmt: skip
        _field_record(field, parent, source, out)
        on_disk += 1
    return out.pos


#: ``ROOT::kInvalidDescriptorId``: the number no field or column has.
_INVALID = 2**64 - 1


def _column_record(column: Any, context: RContext, out: _Out) -> int:
    """One column's record: its type, its width, its field and where its elements begin."""
    mark = out.frame_record()
    on_disk = _ON_DISK_COLUMN_TYPES.get(int(column.GetType()))
    if on_disk is None:
        raise _refusal("unexpected column type")
    out.u16(on_disk)
    out.u16(column.GetBitsOnStorage())
    out.u32(context.GetOnDiskFieldId(column.GetFieldId()))
    flags = 0
    if column.IsDeferredColumn():
        flags |= kFlagDeferredColumn
    if column.GetValueRange() is not None:
        flags |= kFlagHasValueRange
    first = int(column.GetFirstElementIndex())
    if column.IsSuppressedDeferredColumn():
        first = -first
    out.u16(flags) + out.u16(column.GetRepresentationIndex())
    if flags & kFlagDeferredColumn:
        out.i64(first)
    if flags & kFlagHasValueRange:
        low, high = column.GetValueRange() or (0.0, 0.0)
        out.u64(_bits_of(low)) + out.u64(_bits_of(high))
    return out.close(mark)


def _bits_of(value: Any) -> int:
    """A ``double`` as the word a file keeps it in."""
    return int(struct.unpack("<Q", struct.pack("<d", float(value)))[0])


def _columns_of_fields(desc: Any, field_list: Any, context: RContext, out: _Out,
                       for_header_extension: bool) -> None:  # fmt: skip
    """Every stored column of every field of the list, in schema order."""
    extension = None if for_header_extension else desc.GetHeaderExtension()
    for field_id in field_list:
        if extension is not None and extension.ContainsField(field_id):
            continue
        for column in desc.GetColumnIterable(field_id):
            if column.IsAliasColumn():
                continue
            if extension is not None and extension.ContainsExtendedColumnRepresentation(
                column.GetLogicalId()
            ):  # fmt: skip
                continue
            _column_record(column, context, out)
    del for_header_extension


def _alias_column(column: Any, context: RContext, out: _Out) -> int:
    """A projected field's alias column: the stored column it reads, and the field it feeds."""
    mark = out.frame_record()
    out.u32(context.GetOnDiskColumnId(column.GetPhysicalId()))
    out.u32(context.GetOnDiskFieldId(column.GetFieldId()))
    return out.close(mark)


def _alias_columns_of_fields(desc: Any, field_list: Any, context: RContext, out: _Out,
                             for_header_extension: bool) -> None:  # fmt: skip
    extension = None if for_header_extension else desc.GetHeaderExtension()
    for field_id in field_list:
        if extension is not None and extension.ContainsField(field_id):
            continue
        for column in desc.GetColumnIterable(field_id):
            if not column.IsAliasColumn():
                continue
            if extension is not None and extension.ContainsExtendedColumnRepresentation(
                column.GetLogicalId()
            ):  # fmt: skip
                continue
            _alias_column(column, context, out)


def _extra_type_info(info: Any, out: _Out) -> int:
    """One piece of extra type information: its kind, its type and the string it holds."""
    mark = out.frame_record()
    if int(info.GetContentId()) != EExtraTypeInfoIds.kStreamerInfo:
        raise _refusal("unexpected extra type info id")
    out.u32(0x00)
    out.u32(info.GetTypeVersion())
    out.text(info.GetTypeName())
    out.text(info.GetContent())
    return out.close(mark)


def _extra_type_info_list(desc: Any, out: _Out) -> None:
    for info in desc.GetExtraTypeInfoIterable():
        _extra_type_info(info, out)


def _extended_columns(desc: Any, for_header_extension: bool) -> list[Any]:
    """Column descriptors for extra representations in a header extension, or none."""
    extension = desc.GetHeaderExtension() if for_header_extension else None
    if extension is None:
        return []
    return [
        desc.GetColumnDescriptor(each)
        for each in extension.GetExtendedColumnRepresentations()
    ]


def _write_extra_columns(
    extra: list[Any], context: RContext, out: _Out, *, aliases: bool
) -> None:
    """Write either the stored or alias columns from a header extension's representations."""
    emit = _alias_column if aliases else _column_record
    for column in extra:
        if bool(column.IsAliasColumn()) is aliases:
            emit(column, context, out)


def _schema_description(desc: Any, context: RContext, out: _Out,
                        for_header_extension: bool = False) -> int:  # fmt: skip
    """``SerializeSchemaDescription``: the fields needing a frame each, and their columns."""
    n_fields, n_cols, n_aliases, first = _schema_counts(desc, for_header_extension)
    extra = _extended_columns(desc, for_header_extension)
    start = out.pos
    fields = context.GetOnDiskFieldList()[first : first + n_fields]
    mark = out.frame_list(n_fields)
    _field_list(desc, fields, first, context, out)
    out.close(mark, listed=True)
    mark = out.frame_list(n_cols)
    _columns_of_fields(desc, fields, context, out, for_header_extension)
    _write_extra_columns(extra, context, out, aliases=False)
    out.close(mark, listed=True)
    mark = out.frame_list(n_aliases)
    _alias_columns_of_fields(desc, fields, context, out, for_header_extension)
    _write_extra_columns(extra, context, out, aliases=True)
    out.close(mark, listed=True)
    mark = out.frame_list(desc.GetNExtraTypeInfos() if for_header_extension else 0)
    if for_header_extension:
        _extra_type_info_list(desc, out)
    out.close(mark, listed=True)
    return out.pos - start


def _schema_counts(desc: Any, for_header_extension: bool) -> tuple[int, int, int, int]:
    """The fields, stored columns, alias columns and first field number a schema block holds."""
    extension = desc.GetHeaderExtension()
    if for_header_extension:
        if extension is None:
            return 0, 0, 0, 0
        fields = extension.GetNFields()
        stored = extension.GetNPhysicalColumns()
        return (
            fields,
            stored,
            extension.GetNLogicalColumns() - stored,
            desc.GetNFields() - fields - 1,
        )
    if extension is None:
        return (
            desc.GetNFields() - 1,
            desc.GetNPhysicalColumns(),
            desc.GetNLogicalColumns() - desc.GetNPhysicalColumns(),
            0,
        )
    return (
        desc.GetNFields() - extension.GetNFields() - 1,
        desc.GetNPhysicalColumns() - extension.GetNPhysicalColumns(),
        desc.GetNLogicalColumns()
        - desc.GetNPhysicalColumns()
        - (extension.GetNLogicalColumns() - extension.GetNPhysicalColumns()),
        0,
    )


def SerializeSchemaDescription(buffer: Any, desc: Any, context: Any) -> Any:
    """``SerializeSchemaDescription(buffer, desc, context)``: a schema as a header holds it."""
    from .model import RResult

    return RResult(_schema_description(desc, context, _Out(buffer)))


def SerializeHeader(buffer: Any, desc: Any) -> Any:
    """``SerializeHeader(buffer, desc)``: a file's header, and the numbers it assigned."""
    from .model import RResult

    out = _Out(buffer)
    out.u64(kEnvelopeTypeHeader)
    _feature_flags(desc.GetFeatureFlags(), out)
    out.text(desc.GetName())
    out.text(desc.GetDescription())
    out.text(_writer())
    context = RContext()
    context.MapSchema(desc, for_header_extension=False)
    _schema_description(desc, context, out)
    size = out.pos
    context.SetHeaderSize(size + _POSTSCRIPT)
    context.SetHeaderXxHash3(_seal(out, size))
    return RResult(context)


#: ``ROOT_RELEASE``: the release a header names as its writer, which is the format's own.
_WRITER = "ROOT v6.40/04"


def _writer() -> str:
    """The writer a header names, as ROOT writes its release string there."""
    return _WRITER


def _seal(out: _Out, size: int) -> int:
    """An envelope's last word: its length filled into its first, and the XXH3 after it."""
    if out.memory.buf is None:
        out.pos = size + _POSTSCRIPT
        return 0
    if size < _POSTSCRIPT:
        raise _refusal("envelope size too small")
    if size >= 1 << 48:
        raise _refusal("envelope size too big")
    word = struct.unpack("<Q", out.memory.read(0, 8))[0]
    out.memory.write(0, struct.pack("<Q", word | ((size + _POSTSCRIPT) << _SIZE_SHIFT)))
    found = int(_checksum(out.memory.read(0, size)))
    out.pos = size
    out.put(struct.pack("<Q", found))
    return found


def _feature_flags(flags: Any, out: _Out) -> None:
    """The feature flags as the words a file holds: every one but the last marked."""
    held = [int(flag) for flag in flags]
    if not held:
        out.u64(0)
        return
    for at, flag in enumerate(held):
        if flag & (1 << 63):
            raise _refusal("feature flag out of bounds")
        out.u64(flag if at == len(held) - 1 else flag | (1 << 63))


# --- reading a header, a footer and a page list ---------------------------------------


def SerializePageList(buffer: Any, desc: Any, clusters: Any, context: Any) -> Any:
    """``SerializePageList(buffer, desc, clusterIds, context)``: where every page lies.

    One envelope holds each cluster's summary - the entries it spans - and then, cluster by
    cluster, each column's pages as a frame of its own: how many elements a page holds
    (negated when the page is followed by its checksum), where it lies, where the column's
    elements begin in the cluster and with what compression they were written. A column the
    cluster does not store says so by one page-less frame and ROOT's suppressed marker.
    """
    from .model import RResult

    out = _Out(buffer)
    out.u64(kEnvelopeTypePageList)
    out.u64(context.GetHeaderXxHash3())
    ids = [int(each) for each in clusters]
    mark = out.frame_list(len(ids))
    for on_disk in ids:
        cluster = desc.GetClusterDescriptor(context.GetMemClusterId(on_disk))
        info = out.frame_record()
        out.u64(cluster.GetFirstEntryIndex())
        out.u64(cluster.GetNEntries())
        out.put(struct.pack("<B", 0))
        out.close(info)
    out.close(mark, listed=True)
    top = out.frame_list(len(ids))
    for on_disk in ids:
        cluster = desc.GetClusterDescriptor(context.GetMemClusterId(on_disk))
        _cluster_pages(cluster, out)
    out.close(top, listed=True)
    size = out.pos
    _seal(out, size)
    return RResult(size + _POSTSCRIPT)


def _cluster_pages(cluster: Any, out: _Out) -> None:
    """One cluster's columns, each a frame of its pages or of the suppressed marker."""
    columns = sorted(int(range_.GetPhysicalColumnId())
                     for range_ in cluster.GetColumnRangeIterable())  # fmt: skip
    outer = out.frame_list(len(columns))
    for physical in columns:
        _one_column_pages(cluster, physical, out)
    out.close(outer, listed=True)


def _one_column_pages(cluster: Any, physical: int, out: _Out) -> None:
    """One column's pages inside a cluster, or the marker that it has none there."""
    column_range = cluster.GetColumnRange(physical)
    if column_range.IsSuppressed():
        inner = out.frame_list(0)
        out.i64(kSuppressedColumnMarker)
    else:
        infos = cluster.GetPageRange(physical).GetPageInfos()
        inner = out.frame_list(len(infos))
        for info in infos:
            count = int(info.GetNElements())
            out.i32(-count if info.HasChecksum() else count)
            _locator(info.GetLocator(), out)
        out.i64(column_range.GetFirstElementIndex())
        settings = column_range.GetCompressionSettings()
        out.u32(0 if settings is None else settings)
    out.close(inner, listed=True)


def SerializeFooter(buffer: Any, desc: Any, context: Any) -> Any:
    """``SerializeFooter(buffer, desc, context)``: the groups, the extension and the sets."""
    from .model import RResult

    out = _Out(buffer)
    out.u64(kEnvelopeTypeFooter)
    _feature_flags(desc.GetFeatureFlags(), out)
    out.u64(context.GetHeaderXxHash3())
    frame = out.frame_record()
    _schema_description(desc, context, out, for_header_extension=True)
    out.close(frame)
    frame = out.frame_list(desc.GetNClusterGroups())
    for on_disk in range(desc.GetNClusterGroups()):
        _cluster_group(desc.GetClusterGroupDescriptor(context.GetMemClusterGroupId(on_disk)), out)
    out.close(frame, listed=True)
    _announce(desc.GetNAttributeSets())
    frame = out.frame_list(desc.GetNAttributeSets())
    for attr_set in desc.GetAttrSetIterable():
        _attribute_set(attr_set, out)
    out.close(frame, listed=True)
    size = out.pos
    _seal(out, size)
    return RResult(size + _POSTSCRIPT)


def _announce(count: Any) -> None:
    """The line ROOT prints on writing and on reading a footer that links attribute sets."""
    from .attributes import announce

    announce(int(count))


def _cluster_group(group: Any, out: _Out) -> int:
    """One cluster group: the entries it spans, and where its page list lies."""
    mark = out.frame_record()
    out.u64(group.GetMinEntry())
    out.u64(group.GetEntrySpan())
    out.u32(group.GetNClusters())
    out.u64(group.GetPageListLength())
    _locator(group.GetPageListLocator(), out)
    return out.close(mark)


def _attribute_set(attr_set: Any, out: _Out) -> int:
    """One attribute set: its schema version, its anchor and its name."""
    mark = out.frame_record()
    out.u16(attr_set.GetSchemaVersionMajor())
    out.u16(attr_set.GetSchemaVersionMinor())
    out.u32(attr_set.GetAnchorLength())
    _locator(attr_set.GetAnchorLocator(), out)
    out.text(attr_set.GetName())
    return out.close(mark)


def SerializeAttributeSet(attr_set: Any, buffer: Any) -> Any:
    """``SerializeAttributeSet(set, buffer)``: one attribute set's record."""
    from .model import RResult

    return RResult(_attribute_set(attr_set, _Out(buffer)))


class _Left:
    """How far into a frame a deserialiser has read, and how much of it is left."""

    __slots__ = ("_memory", "at", "_end")

    def __init__(self, memory: _Memory, at: int, size: int) -> None:
        self._memory = memory
        self.at = at
        self._end = size

    def left(self) -> int:
        return self._end - self.at

    def advance(self, by: int) -> None:
        self.at += by

    def move_to(self, at: int) -> None:
        """Continue after a frame that ended at ``at``, which is where its length says."""
        self.at = at

    def read(self, size: int) -> bytes:
        if self.left() < size:
            raise _refusal("frame too short")
        found = self._memory.read(self.at, size)
        self.at += size
        return found

    def u16(self) -> int:
        return int(struct.unpack("<H", self.read(2))[0])

    def u32(self) -> int:
        return int(struct.unpack("<I", self.read(4))[0])

    def u64(self) -> int:
        return int(struct.unpack("<Q", self.read(8))[0])

    def i64(self) -> int:
        return int(struct.unpack("<q", self.read(8))[0])

    def string(self) -> str:
        """A string as a frame holds it: its length, then its bytes."""
        held = _Number()
        found = DeserializeString(self._memory.read(self.at, self.left()), self.left(), held)
        if not found:
            raise _refusal(found.GetError().GetReport())
        self.advance(int(found.Unwrap()))
        return str(held.value)

    def inside(self, at: int, end: int) -> _Left:
        """A frame's contents, which start after its preamble and end where it says."""
        return _Left(self._memory, at, end)


def _frame_bounds(memory: _Memory, left: _Left) -> tuple[int, int, int]:
    """A frame's items, the offset its contents start at, and the offset it ends at.

    ROOT's frames declare their own length, negated for a list frame, and a list's item
    count follows the length.
    """
    found = DeserializeFrameHeader(memory.read(left.at, left.left()), left.left(),
                                   _Number(), _Number())  # fmt: skip
    if not found:
        raise _refusal(found.GetError().GetReport())
    taken = int(found.Unwrap())
    marker = int(struct.unpack("<q", memory.read(left.at, _RECORD_PREAMBLE))[0])
    size = -marker if marker < 0 else marker
    count = 0
    if marker < 0:
        count = int(struct.unpack("<I", memory.read(left.at + _RECORD_PREAMBLE, 4))[0])
    return count, left.at + taken, left.at + size


def DeserializeField(buffer: Any, bufsize: Any, builder: Any) -> Any:
    """``DeserializeField(buffer, size, builder)``: one field's record into a builder."""
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    _, start, end = _frame_bounds(memory, left)
    inside = left.inside(start, end)
    builder.FieldVersion(inside.u32())
    builder.TypeVersion(inside.u32())
    builder.ParentId(inside.u32())
    structure = _Number()
    found = DeserializeFieldStructure(inside._memory.read(inside.at, inside.left()), structure)
    if not found:
        return found
    inside.advance(int(found.Unwrap()))
    builder.Structure(int(structure.value))
    flags = inside.u16()
    builder.FieldName(inside.string())
    builder.TypeName(inside.string())
    builder.TypeAlias(inside.string())
    builder.FieldDescription(inside.string())
    if flags & kFlagRepetitiveField:
        builder.NRepetitions(inside.u64())
    if flags & kFlagProjectedField:
        builder.ProjectionSourceId(inside.u32())
    if flags & kFlagHasTypeChecksum:
        builder.TypeChecksum(inside.u32())
    if flags & kFlagIsSoACollection:
        builder.IsSoACollection(True)
    return RResult(end)


def DeserializeColumn(buffer: Any, bufsize: Any, builder: Any) -> Any:
    """``DeserializeColumn(buffer, size, builder)``: one column's record into a builder."""
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    _, start, end = _frame_bounds(memory, left)
    inside = left.inside(start, end)
    kind = _Number()
    found = DeserializeColumnType(memory.read(inside.at, inside.left()), kind)
    if not found:
        return found
    inside.advance(int(found.Unwrap()))
    bits = inside.u16()
    field_id = inside.u32()
    flags = inside.u16()
    representation = inside.u16()
    first = 0
    if flags & kFlagDeferredColumn:
        first = inside.i64()
    if flags & kFlagHasValueRange:
        builder.ValueRange(_double_of(inside.u64()), _double_of(inside.u64()))
    builder.FieldId(field_id)
    builder.BitsOnStorage(bits)
    builder.Type(int(kind.value))
    builder.RepresentationIndex(representation)
    builder.FirstElementIndex(abs(first))
    if first < 0:
        builder.SetSuppressedDeferred()
    return RResult(end)


def _double_of(word: Any) -> float:
    """A word read back as the ``double`` a file keeps its value range in."""
    return float(struct.unpack("<d", struct.pack("<Q", int(word)))[0])


def DeserializeAliasColumn(buffer: Any, bufsize: Any, physical: Any, field: Any) -> Any:
    """``DeserializeAliasColumn(buffer, size, physicalId, fieldId)``: which column it reads."""
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    _, start, end = _frame_bounds(memory, left)
    inside = left.inside(start, end)
    _write_number(physical, inside.u32())
    _write_number(field, inside.u32())
    return RResult(end)


def DeserializeExtraTypeInfo(buffer: Any, bufsize: Any, builder: Any) -> Any:
    """``DeserializeExtraTypeInfo(buffer, size, builder)``: one piece of type information."""
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    _, start, end = _frame_bounds(memory, left)
    inside = left.inside(start, end)
    kind = _Number()
    found = DeserializeExtraTypeInfoId(memory.read(inside.at, inside.left()), kind)
    if not found:
        return found
    inside.advance(int(found.Unwrap()))
    builder.ContentId(int(kind.value))
    builder.TypeVersion(inside.u32())
    builder.TypeName(inside.string())
    builder.Content(inside.string())
    return RResult(end)


def DeserializeHeader(buffer: Any, bufsize: Any, builder: Any) -> Any:
    """``DeserializeHeader(buffer, size, builder)``: a file's header into a descriptor."""
    from .descriptor import RFieldDescriptorBuilder

    memory = _Memory(buffer)
    hashed = _Number()
    left = _Left(memory, 0, int(bufsize))
    found = DeserializeEnvelope(memory, bufsize, kEnvelopeTypeHeader, hashed)
    if not found:
        return found
    left.advance(int(found.Unwrap()))
    builder.SetOnDiskHeaderXxHash3(hashed.value)
    found = _read_feature_flags(memory, left)
    if not found:
        return found
    builder.SetNTuple(left.string(), left.string())
    left.string()  # the writer's own name, which no descriptor keeps
    builder.AddField(_zero_field(RFieldDescriptorBuilder))
    return DeserializeSchemaDescription(memory.read(left.at, left.left()), left.left(), builder)


def _zero_field(field_builder: Any) -> Any:
    """The field zero a header does not hold: ROOT's descriptor adds it before the rest."""
    made = field_builder()
    made.FieldId(kZeroFieldId)
    made.Structure(1)
    return made.MakeDescriptor().Unwrap()


def _read_feature_flags(memory: _Memory, left: _Left) -> Any:
    """The feature flags of a header or a footer, refused if they ask for what this has not."""
    from .model import RResult

    flags = _vector_of_numbers()
    found = DeserializeFeatureFlags(memory.read(left.at, left.left()), left.left(), flags)
    if not found:
        return found
    left.advance(int(found.Unwrap()))
    _check_feature_flags(flags)
    return RResult(True)


def _vector_of_numbers() -> Any:
    """ROOT's ``std::vector<std::uint64_t>``, which a deserialiser fills."""
    from ..stl import std

    return std.vector["std::uint64_t"]([])


def _check_feature_flags(flags: Any) -> None:
    """Refuse a file that needs a feature this reader does not have, as ROOT does."""
    for at, word in enumerate(flags):
        if not word:
            continue
        bit = 0
        while not word & (1 << bit):
            bit += 1
        raise _refusal(f"unsupported format feature: {at * 64 + bit}")


def DeserializeFooter(buffer: Any, bufsize: Any, builder: Any) -> Any:
    """``DeserializeFooter(buffer, size, builder)``: the groups, the extension and the sets."""
    from .descriptor import RNTupleAttrSetDescriptorBuilder
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    found = DeserializeEnvelope(memory, bufsize, kEnvelopeTypeFooter)
    if not found:
        return found
    left.advance(int(found.Unwrap()))
    found = _read_feature_flags(memory, left)
    if not found:
        return found
    if left.u64() != builder.GetDescriptor().GetOnDiskHeaderXxHash3():
        return RResult(error="XxHash-3 mismatch between header and footer")
    return _footer_rest(memory, left, builder, RNTupleAttrSetDescriptorBuilder)


def _footer_rest(memory: _Memory, left: _Left, builder: Any, set_builder: Any) -> Any:
    """A footer's schema extension, its cluster groups and its attribute sets."""
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    del count
    if end > start:
        builder.BeginHeaderExtension()
        found = DeserializeSchemaDescription(memory.read(start, end - start), end - start, builder)
        if not found:
            return found
    left.move_to(end)
    found = _deserialize_groups(memory, left, builder)
    if not found:
        return found
    if left.left() > 8:
        return _deserialize_attr_sets(memory, left, builder, set_builder)
    return RResult(True)


def _deserialize_groups(memory: _Memory, left: _Left, builder: Any) -> Any:
    """The cluster groups a footer lists, each with the page list it describes."""
    from .descriptor import RClusterGroupDescriptorBuilder
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    inside = left.inside(start, end)
    for group_id in range(count):
        group = RClusterGroup()
        found = DeserializeClusterGroup(memory.read(inside.at, inside.left()), inside.left(),
                                        group)  # fmt: skip
        if not found:
            return found
        inside.advance(int(found.Unwrap()))
        builder.AddToOnDiskFooterSize(group.fPageListEnvelopeLink.fLocator.GetNBytesOnStorage())
        made = RClusterGroupDescriptorBuilder()
        made.ClusterGroupId(group_id)
        made.PageListLocator(group.fPageListEnvelopeLink.fLocator)
        made.PageListLength(group.fPageListEnvelopeLink.fLength)
        made.MinEntry(group.fMinEntry)
        made.EntrySpan(group.fEntrySpan)
        made.NClusters(group.fNClusters)
        builder.AddClusterGroup(made.MoveDescriptor().Unwrap())
    left.move_to(end)
    return RResult(True)


def _deserialize_attr_sets(memory: _Memory, left: _Left, builder: Any, set_builder: Any) -> Any:
    """The attribute sets a footer links, which a footer before 1.0.1.0 does not hold."""
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    _announce(count)
    inside = left.inside(start, end)
    for _ in range(count):
        made = set_builder()
        found = DeserializeAttributeSet(memory.read(inside.at, inside.left()), inside.left(),
                                        made)  # fmt: skip
        if not found:
            return found
        inside.advance(int(found.Unwrap()))
        builder.AddAttributeSet(made.MoveDescriptor().Unwrap())
    left.move_to(end)
    return RResult(True)


def DeserializeAttributeSet(buffer: Any, bufsize: Any, builder: Any) -> Any:
    """``DeserializeAttributeSet(buffer, size, builder)``: one set's name, version and anchor."""
    from .descriptor import RNTupleLocator
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    _, start, end = _frame_bounds(memory, left)
    if end - start < 8:
        return RResult(error="record frame too short")
    inside = left.inside(start, end)
    major, minor = inside.u16(), inside.u16()
    anchor = inside.u32()
    locator = RNTupleLocator()
    found = DeserializeLocator(memory.read(inside.at, inside.left()), inside.left(), locator)
    if not found:
        return found
    inside.advance(int(found.Unwrap()))
    name = inside.string()
    builder.SchemaVersion(major, minor)
    builder.AnchorLength(anchor)
    builder.AnchorLocator(locator)
    builder.Name(name)
    return RResult(end)


def DeserializeSchemaDescription(buffer: Any, bufsize: Any, builder: Any) -> Any:
    """``DeserializeSchemaDescription(buffer, size, builder)``: fields, columns and type info."""
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    for read in (_field_records, _column_records, _alias_records, _extra_type_info_records):
        found = read(memory, left, builder)
        if not found:
            return found
    return RResult(True)


def _field_records(memory: _Memory, left: _Left, builder: Any) -> Any:
    """The fields of a schema block, linked into the descriptor as the file lists them."""
    from .descriptor import RFieldDescriptorBuilder
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    first = builder.GetDescriptor().GetNFields() - 1
    inside = left.inside(start, end)
    for at in range(count):
        field_id = first + at
        made = RFieldDescriptorBuilder()
        found = DeserializeField(memory.read(inside.at, inside.left()), inside.left(), made)
        if not found:
            return found
        inside.advance(int(found.Unwrap()))
        if field_id == made.GetParentId():
            made.ParentId(kZeroFieldId)
        descriptor = made.FieldId(field_id).MakeDescriptor()
        if not descriptor:
            return descriptor
        parent = descriptor.Unwrap().GetParentId()
        source = descriptor.Unwrap().GetProjectionSourceId()
        builder.AddField(descriptor.Unwrap())
        found = builder.AddFieldLink(parent, field_id)
        if not found:
            return found
        if int(source) != _INVALID:
            found = builder.AddFieldProjection(source, field_id)
            if not found:
                return found
    left.move_to(end)
    return RResult(True)


def _next_column_index(builder: Any, field_id: Any, representation: Any) -> int:
    """The index a column takes, counted from the columns the field already holds."""
    columns = builder.GetDescriptor().GetFieldDescriptor(field_id).GetLogicalColumnIds()
    if not columns:
        return 0
    last = builder.GetDescriptor().GetColumnDescriptor(columns[-1])
    return last.GetIndex() + 1 if last.GetRepresentationIndex() == int(representation) else 0


def _column_records(memory: _Memory, left: _Left, builder: Any) -> Any:
    """The stored columns of a schema block, numbered as the file lists them."""
    from .descriptor import RColumnDescriptorBuilder
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    if builder.GetDescriptor().GetNLogicalColumns() > builder.GetDescriptor().GetNPhysicalColumns():
        builder.ShiftAliasColumns(count)
    first = builder.GetDescriptor().GetNPhysicalColumns()
    inside = left.inside(start, end)
    for at in range(count):
        made = RColumnDescriptorBuilder()
        found = DeserializeColumn(memory.read(inside.at, inside.left()), inside.left(), made)
        if not found:
            return found
        inside.advance(int(found.Unwrap()))
        made.Index(_next_column_index(builder, made.GetFieldId(), made.GetRepresentationIndex()))
        made.LogicalColumnId(first + at)
        made.PhysicalColumnId(first + at)
        descriptor = made.MakeDescriptor()
        if not descriptor:
            return descriptor
        found = builder.AddColumn(descriptor.Unwrap())
        if not found:
            return found
    left.move_to(end)
    return RResult(True)


def _alias_records(memory: _Memory, left: _Left, builder: Any) -> Any:
    """The alias columns of a schema block: a field reading another field's column."""
    from .descriptor import RColumnDescriptorBuilder
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    first = builder.GetDescriptor().GetNLogicalColumns()
    inside = left.inside(start, end)
    for at in range(count):
        physical, field = _Number(), _Number()
        found = DeserializeAliasColumn(memory.read(inside.at, inside.left()), inside.left(),
                                       physical, field)  # fmt: skip
        if not found:
            return found
        inside.advance(int(found.Unwrap()))
        stored = builder.GetDescriptor().GetColumnDescriptor(int(physical.value))
        made = RColumnDescriptorBuilder()
        made.LogicalColumnId(first + at)
        made.PhysicalColumnId(int(physical.value))
        made.FieldId(int(field.value))
        made.BitsOnStorage(stored.GetBitsOnStorage())
        made.ValueRange(stored.GetValueRange())
        made.Type(stored.GetType())
        made.RepresentationIndex(stored.GetRepresentationIndex())
        made.Index(_next_column_index(builder, made.GetFieldId(), made.GetRepresentationIndex()))
        descriptor = made.MakeDescriptor()
        if not descriptor:
            return descriptor
        found = builder.AddColumn(descriptor.Unwrap())
        if not found:
            return found
    left.move_to(end)
    return RResult(True)


def _extra_type_info_records(memory: _Memory, left: _Left, builder: Any) -> Any:
    """The extra type information of a schema block, in the only kind ROOT writes."""
    from .descriptor import RExtraTypeInfoDescriptorBuilder
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    inside = left.inside(start, end)
    for _ in range(count):
        made = RExtraTypeInfoDescriptorBuilder()
        found = DeserializeExtraTypeInfo(memory.read(inside.at, inside.left()),
                                         inside.left(), made)  # fmt: skip
        if not found:
            return found
        inside.advance(int(found.Unwrap()))
        descriptor = made.MoveDescriptor()
        if descriptor:
            builder.AddExtraTypeInfo(descriptor.Unwrap())
    left.move_to(end)
    return RResult(True)


def DeserializePageListRaw(buffer: Any, bufsize: Any, group: Any, desc: Any) -> Any:
    """``DeserializePageListRaw(buffer, size, groupId, desc)``: the page lists' clusters."""
    from .descriptor import RClusterDescriptorBuilder
    from .model import RResult

    memory = _Memory(buffer)
    left = _Left(memory, 0, int(bufsize))
    found = DeserializeEnvelope(memory, bufsize, kEnvelopeTypePageList)
    if not found:
        return found
    left.advance(int(found.Unwrap()))
    if left.left() < 8:
        return RResult(error="page list too short")
    if left.u64() != desc.GetOnDiskHeaderXxHash3():
        return RResult(error="XxHash-3 mismatch between header and page list")
    first = 0
    for at in range(int(group)):
        first += int(desc.GetClusterGroupDescriptor(at).GetNClusters())
    builders = _cluster_summaries(memory, left, first, RClusterDescriptorBuilder)
    if not builders:
        return builders
    return _cluster_page_ranges(memory, left, builders.Unwrap())


def _cluster_summaries(memory: _Memory, left: _Left, first: int, cluster_builder: Any) -> Any:
    """Each cluster's summary: the entries it spans, which is what a page list starts with."""
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    inside = left.inside(start, end)
    made = []
    for at in range(count):
        summary = RClusterSummary()
        found = DeserializeClusterSummary(memory.read(inside.at, inside.left()),
                                         inside.left(), summary)  # fmt: skip
        if not found:
            return found
        inside.advance(int(found.Unwrap()))
        builder = cluster_builder()
        builder.ClusterId(first + at)
        builder.FirstEntryIndex(summary.fFirstEntry)
        builder.NEntries(summary.fNEntries)
        made.append(builder)
    left.move_to(end)
    return RResult(made)


def _cluster_page_ranges(memory: _Memory, left: _Left, builders: Any) -> Any:
    """Each cluster's columns: their pages, or ROOT's marker for a suppressed one."""
    from .descriptor import RClusterDescriptor
    from .model import RResult

    count, start, end = _frame_bounds(memory, left)
    if count != len(builders):
        return RResult(error="mismatch between number of clusters and number of cluster summaries")
    inside = left.inside(start, end)
    for at in range(count):
        found = _one_cluster(memory, inside, builders[at], RClusterDescriptor)
        if not found:
            return found
    left.move_to(end)
    return RResult(builders)


def _one_cluster(memory: _Memory, inside: _Left, builder: Any, cluster: Any) -> Any:
    """One cluster's columns, each numbered by where it lies in the schema."""
    from .model import RResult

    count, start, end = _frame_bounds(memory, inside)
    columns = inside.inside(start, end)
    for physical in range(count):
        found = _one_column(memory, columns, builder, physical, cluster)
        if not found:
            return found
    inside.move_to(end)
    return RResult(True)


def _one_column(memory: _Memory, columns: _Left, builder: Any, physical: int, cluster: Any) -> Any:
    """One column's pages in one cluster, and where its elements begin."""
    from .model import RResult

    count, start, end = _frame_bounds(memory, columns)
    pages = cluster.RPageRange(physical)
    inside = columns.inside(start, end)
    for _ in range(count):
        found = _page(inside, pages, cluster)
        if not found:
            return found
    offset = inside.i64()
    if offset < 0:
        if count > 0:
            return RResult(error="unexpected non-empty page list")
        builder.MarkSuppressedColumnRange(physical)
    else:
        found = builder.CommitColumnRange(physical, offset, inside.u32(), pages)
        if not found:
            return found
    columns.move_to(end)
    return RResult(True)


def _page(inside: _Left, pages: Any, cluster: Any) -> Any:
    """One page: how many elements it holds, where it lies, and whether a checksum follows."""
    from .descriptor import RNTupleLocator
    from .model import RResult

    count = int(struct.unpack("<i", inside.read(4))[0])
    locator = RNTupleLocator()
    found = DeserializeLocator(inside._memory.read(inside.at, inside.left()), inside.left(),
                               locator)  # fmt: skip
    if not found:
        return found
    inside.advance(int(found.Unwrap()))
    pages.GetPageInfos().emplace_back(cluster.RPageInfo(abs(count), locator, count < 0))
    return RResult(True)


def DeserializePageList(buffer: Any, bufsize: Any, group: Any, desc: Any, mode: Any) -> Any:
    """``DeserializePageList(buffer, size, groupId, desc, mode)``: a reader's clusters.

    The mode says what the pages are for: a reader needs the windows of the columns a model
    extension added filled in as well (``kForReading``), a writer only the suppressed ones,
    and an inspection neither.
    """
    from .model import RResult

    found = DeserializePageListRaw(buffer, bufsize, group, desc)
    if not found:
        return found
    clusters = []
    for builder in found.Unwrap():
        if int(mode) != EDescriptorDeserializeMode.kRaw:
            fixed = builder.CommitSuppressedColumnRanges(desc)
            if not fixed:
                return fixed
            if int(mode) == EDescriptorDeserializeMode.kForReading:
                builder.AddExtendedColumnRanges(desc)
        clusters.append(builder.MoveDescriptor().Unwrap())
    added = desc.AddClusterGroupDetails(int(group), clusters)
    if not added:
        return added
    return RResult(True)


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
    """``RNTupleSerializer::EDescriptorDeserializeMode``: what a page list being read is for.

    An inspection keeps the pages exactly as the file describes them, a writer wants the
    suppressed windows filled in, and a reader wants the columns a model extension added
    filled in as well.
    """

    kRaw = 0
    kForWriting = 1
    kForReading = 2


def _swapped(width: int) -> Any:
    """``RByteSwap<N>::bswap``: a number of that width with its bytes the other way round.

    What is swapped is the memory a variable holds, so the type it was declared with decides
    how the value is read: a ``double``'s bytes are its sign, exponent and mantissa, and
    ``ByteSwapIfNecessary<T>`` swaps them through ``*reinterpret_cast<T *>(&value)``. A value
    handed as a cell is the value the cell holds, which is what ``held`` reads.
    """

    def swap(value: Any) -> Any:
        kind = _DTYPES.get(getattr(value, "ctype", "") or "")
        dtype = np.dtype(kind) if kind is not None else np.dtype(f"u{width}")
        raw = np.array([held(value)], dtype=dtype).tobytes()
        return np.frombuffer(raw[::-1], dtype=dtype)[0].item()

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


#: ``RNTupleSerializer::StreamerInfoMap_t``: ``ROOT::RNTuple``'s
#: ``std::map<UInt_t, TStreamerInfo*>`` - the layouts a footer's streamer-info record
#: describes, by the version number each one lays out, which is the map's own sorted order.
StreamerInfoMap_t = _std.map["unsigned int", "TStreamerInfo*"]


def SerializeStreamerInfos(infos: Any) -> bytes:
    """``SerializeStreamerInfos(infos)``: the layouts as ``TBufferFile`` writes a ``TList``
    of them - the content a footer's streamer-info extra type info holds, which is how a
    file says what the classes of the fields it wrote looked like.

    Each layout is the list's one entry: its length ahead of it, its class named the
    first time it is met and counted after that, and its checksum, version and elements
    in between. An empty map is the empty list, which is what ROOT writes for classes
    that need no description; the map's own order is the numbers', as a ``std::map``
    keeps it, so the same map always gives the same bytes.
    """
    from ...writer import WBuffer, _entry_into

    held = infos.items() if hasattr(infos, "items") else list(infos)
    #: the length, tag and class name the list is read by - fourteen bytes, which a
    #: reference back into the list is counted from, as ``WriteObject`` counts every
    #: reference from the head of the buffer it writes: the body's own positions
    #: would leave a class's second spelling pointing before the first one.
    head = 4 + 4 + 6
    buf = WBuffer(head)
    buf.backrefs = True
    index = buf.start(5)
    buf.tobject()
    buf.string("")
    buf.i32(len(held))
    for _number, info in held:
        layout = getattr(info, "_layout", None)
        if layout is None:
            raise _refusal(
                f"the streamer info of {info.GetName()} is not written: it lays no class out, "
                "and a footer that said nothing about the class it was given would be worse"
            )
        _entry_into(buf, info.GetName(), *layout)
    buf.end(index)
    inner = bytes(buf.data)
    #: the tag and the name a list is read by, then the list itself: the number the
    #: leading word says is every byte after that word, as ``WriteObject`` counts it.
    count = 4 + 6 + len(inner)
    return struct.pack(">I", 0x40000000 | count) + b"\xff\xff\xff\xffTList\x00" + inner


def DeserializeStreamerInfos(content: Any) -> Any:
    """``DeserializeStreamerInfos(content)``: the layouts the content holds, handed back
    as an ``RResult`` - a ``TList`` of streamer infos, each read whole and kept by the
    number of the version it lays out, which is what a footer's record is read into.

    Each layout is checked against the class it names, as ROOT's reader checks it, and
    the class's own layout of that version is kept - the one the file read gave it if
    it had none - so that asking a class for its layout after this finds the file's.
    """
    from ...buffer import Buffer
    from ...streamers import FULL
    from ..core.reflection import TClass, TStreamerInfo
    from .model import RResult

    buf = Buffer(content)
    word = buf.u32()
    if not word & 0x40000000:
        raise _refusal("the streamer infos are not an object stream: no length is said ahead")
    if buf.u32() != 0xFFFFFFFF:
        raise _refusal("the streamer infos are not an object stream: no class is named")
    if buf.cstring() != "TList":
        raise _refusal("the streamer infos are not held in a TList")
    listed = buf.tlist(FULL)
    infos = StreamerInfoMap_t()
    for kind, each in zip(listed.classes, listed, strict=True):
        if kind != "TStreamerInfo":
            raise _refusal(
                f"a streamer info list holding a {kind} is not read: the record "
                "names one layout of one class per entry"
            )
        cls, layout = each
        info = TStreamerInfo(cls, layout)
        info.BuildCheck()
        kept = TClass.GetClass(cls, load=False, silent=True)
        held = kept.GetStreamerInfo(info.GetClassVersion()) if kept is not None else None
        chosen = held if held is not None else info
        infos[chosen.GetNumber()] = chosen
    return RResult(infos)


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
    StreamerInfoMap_t = StreamerInfoMap_t
    SerializeStreamerInfos = staticmethod(SerializeStreamerInfos)
    DeserializeStreamerInfos = staticmethod(DeserializeStreamerInfos)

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
    RContext = RContext
    SerializeSchemaDescription = staticmethod(SerializeSchemaDescription)
    SerializeHeader = staticmethod(SerializeHeader)
    SerializePageList = staticmethod(SerializePageList)
    SerializeFooter = staticmethod(SerializeFooter)
    SerializeAttributeSet = staticmethod(SerializeAttributeSet)
    DeserializeSchemaDescription = staticmethod(DeserializeSchemaDescription)
    DeserializeHeader = staticmethod(DeserializeHeader)
    DeserializePageList = staticmethod(DeserializePageList)
    DeserializePageListRaw = staticmethod(DeserializePageListRaw)
    DeserializeFooter = staticmethod(DeserializeFooter)
    DeserializeAttributeSet = staticmethod(DeserializeAttributeSet)
