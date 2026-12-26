"""ROOT's sockets and messages: ``TServerSocket``, ``TSocket``, ``TMessage`` and ``TMonitor``.

ROOT's network classes are a thin layer over the C library's, and so are these:
:class:`TServerSocket` binds and listens, :class:`TSocket` connects and carries
messages, :class:`TMonitor` says which of several sockets has something waiting,
:class:`TInetAddress` is what ``GetInetAddress`` answers with. A port of ``0``
asks the system for a free one; ROOT instead searches upward from 5000 and
records the one it found, which is the same free port by another rule - nothing
a program can tell apart, since both give a port it can connect to.

What goes on the wire is ROOT's own framing, so an ``xrdroot`` program talks to a
ROOT one. A message is the length of what follows, the word saying what kind of
message it is, and then the payload; a message with a compression level set goes
compressed, as ``TMessage::Compress`` compresses it. A string payload is the
characters and a NUL, as ``TBufferFile::WriteString`` writes them. An object
payload is its class's name and then the bytes the file writer would put in a
key, as ``TBufferFile::WriteObjectAny`` writes them - so the objects crossing a
socket are the ones crossing a file, written and read by the same code, and
neither side invents a format. What this kit cannot lay out is refused rather
than guessed at.
"""

from __future__ import annotations

import select as _select
import socket as _socket
import struct
import sys
import time
from typing import Any

import numpy as np

from ...buffer import BYTE_COUNT_MASK, NEW_CLASS_TAG, Buffer
from ...compression import HEADER as ZIP_HEADER
from ...compression import compress, decompress, spelled
from ...cppstd.buffers import CharBuffer, text_into
from ...errors import FormatError, UnsupportedFeatureError
from ...interp import LISTS, OBJECT_ARRAYS
from ...kinds import dress
from ...rdobjects import reader_for
from ...wdeclared import Catalogue, parse_type
from ...winfo import INFOS
from ...writer import WBuffer, _payload
from .compressions import _unzip_header_fields
from .messages import message as report
from .records import recorded
from .refs import store
from .strings import TString
from .wrapping import from_members, wrap

__all__ = [
    "ESendRecvOptions",
    "ESockOptions",
    "ESocketBindOption",
    "TInetAddress",
    "TMessage",
    "TMonitor",
    "TServerSocket",
    "TSocket",
    "kMESS_ACK",
    "kMESS_ANY",
    "kMESS_CINT",
    "kMESS_NOTOK",
    "kMESS_OBJECT",
    "kMESS_OK",
    "kMESS_PROCESSID",
    "kMESS_STREAMERINFO",
    "kMESS_STRING",
    "kDefault",
    "kInaddrAny",
    "kInaddrLoopback",
    "kKeepAlive",
    "kMESS_ZIP",
    "kNoBlock",
    "kNoDelay",
    "kNoSocket",
    "kOob",
    "kOobInline",
    "kReuseAddr",
    "kRecvBuffer",
    "kSendBuffer",
]

# ---- ROOT's message types, from ``MessageTypes.h`` --------------------------

#: ``kMESS_ANY``: a message with no kind of its own, which is what a ``TMessage`` starts as.
kMESS_ANY = 0
#: ``kMESS_OK``: everything went right.
kMESS_OK = 1
#: ``kMESS_NOTOK``: it did not.
kMESS_NOTOK = 2
#: ``kMESS_STRING``: what follows is a string, its characters and a NUL.
kMESS_STRING = 3
#: ``kMESS_OBJECT``: what follows is an object, its class named in front of it.
kMESS_OBJECT = 4
#: ``kMESS_CINT``: what follows is an interpreter command.
kMESS_CINT = 5
#: ``kMESS_STREAMERINFO``: what follows describes a class rather than carrying data.
kMESS_STREAMERINFO = 6
#: ``kMESS_PROCESSID``: what follows numbers a process, for the ``TRef``s that name it.
kMESS_PROCESSID = 7
#: ``kMESS_ZIP``: ORed into a message's kind when its payload went on the wire compressed.
kMESS_ZIP = 0x20000000
#: ``kMESS_ACK``: ORed into a message's kind to make the sender wait for the receiver's "ok".
kMESS_ACK = 0x10000000

#: The two words in front of every message's payload: its length and its kind.
HEADER = 8
#: The shortest message ROOT will compress, being 256 bytes and the message's own header.
SMALLEST_COMPRESSED = 256 + HEADER

#: ``ROOT::RCompressionSetting::EDefaults::kUseCompiledDefault``: zlib at level 1.
COMPRESSED_DEFAULT = 101
#: ``ROOT::RCompressionSetting::ELevel::kUseMin``: the level ``SetCompressionLevel()`` takes.
LOWEST_LEVEL = 1
#: ``ROOT::RCompressionSetting::EAlgorithm::kUseGlobal``: the algorithm a level-only setting uses.
GLOBAL_ALGORITHM = 0
#: ``ROOT::RCompressionSetting::EAlgorithm::kOldCompressionAlgo``, which this kit does not write.
OLD_ALGORITHM = 3
#: ``ROOT::RCompressionSetting::EAlgorithm::kUndefined``: past the algorithms ROOT has.
UNDEFINED_ALGORITHM = 6


class ESockOptions:
    """``ESockOptions``: the socket options ``GetOption`` and ``SetOption`` name."""

    kSendBuffer = 0
    kRecvBuffer = 1
    kOobInline = 2
    kKeepAlive = 3
    kReuseAddr = 4
    kNoDelay = 5
    kNoBlock = 6
    kProcessGroup = 7
    kAtMark = 8
    kBytesToRead = 9


class ESendRecvOptions:
    """``ESendRecvOptions``: whether a raw transfer goes out of band, and whether it waits."""

    kDefault = 0
    kOob = 1
    kNoBlock = 2


class ESocketBindOption:
    """``ESocketBindOption``: which interfaces a server socket is bound to."""

    kInaddrAny = 0
    kInaddrLoopback = 1


#: ROOT declares these unscoped - ``ESockOptions`` in ``TSystem.h``, ``ESendRecvOptions`` and
#: ``ESocketBindOption`` beside the socket classes - so a macro names them bare: ``kSendBuffer``,
#: ``kDefault``, ``kInaddrAny``. There is one of each here, at the module's own level.
#: ``kNoBlock`` stays inside its class: ROOT has the name in both enums, and a macro that means
#: the send/recv one says ``ESendRecvOptions.kNoBlock``.
kSendBuffer = ESockOptions.kSendBuffer
kRecvBuffer = ESockOptions.kRecvBuffer
kOobInline = ESockOptions.kOobInline
kKeepAlive = ESockOptions.kKeepAlive
kReuseAddr = ESockOptions.kReuseAddr
kNoDelay = ESockOptions.kNoDelay
kNoBlock = ESockOptions.kNoBlock
kDefault = ESendRecvOptions.kDefault
kOob = ESendRecvOptions.kOob
kInaddrAny = ESocketBindOption.kInaddrAny
kInaddrLoopback = ESocketBindOption.kInaddrLoopback


class TInetAddress:
    """``TInetAddress``: the address a socket is bound to or connected to."""

    __slots__ = ("_address", "_port", "_name", "_valid")

    def __init__(
        self, address: str = "0.0.0.0", port: int = 0, name: str = "", valid: bool = False
    ) -> None:
        self._address = str(address)
        self._port = int(port)
        self._name = str(name)
        self._valid = bool(valid)

    def GetHostAddress(self) -> str:
        """The number the address is, as ``inet_ntoa`` writes it - ``127.0.0.1``."""
        return self._address

    def GetHostName(self) -> str:
        """The name the address has: ``localhost`` for a loopback one, else this host's."""
        return self._name

    def GetPort(self) -> int:
        return self._port

    def IsValid(self) -> bool:
        """Is this an address a socket gave, rather than the empty one a class starts with?"""
        return self._valid

    def Print(self, option: Any = "") -> None:
        """ROOT's ``Print``: the name and the number with the port, then the number alone.

        ``TInetAddress::Print`` writes ``<name>/<number> (port <n>)``, or
        ``(not connected)`` for an address no socket gave, and then each number
        under ``Address:``. This kit keeps the one number a socket told it.
        """
        del option
        ending = "(not connected)" if self._port < 0 else f"(port {self._port})"
        print(f"{self._name}/{self._address} {ending}")
        if self._valid:
            print(f"Address: {self._address}")

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TInetAddress):
            return NotImplemented
        return (self._address, self._port) == (other._address, other._port)

    def __hash__(self) -> int:
        return hash((self._address, self._port))

    def __str__(self) -> str:
        return f"{self._address}:{self._port}"


#: The name a loopback address has, which ROOT answers for one bound to ``127.0.0.1``.
LOOPBACK_NAME = "localhost"

#: What a local socket answers for the address it has none of - measured on ROOT 6.40.
EMPTY_ADDRESS = "0.0.0.0"
UNKNOWN_HOST = "UnknownHost"
LOCAL_PORT = -1


# ---- what a message's objects are read by -----------------------------------


def _algorithm(settings: int) -> str:
    """The compressor a ROOT compression setting names, refusing the one not written here.

    A setting is ``algorithm * 100 + level``, and algorithm ``0`` - which a level
    set on its own leaves behind - is ROOT's global default, zlib. ROOT's
    pre-2005 algorithm is the one this kit will not write: it is the same deflate
    stream under another signature, and no ROOT of this century asks for it.
    """
    if settings >= 0 and settings // 100 == OLD_ALGORITHM:
        raise UnsupportedFeatureError(
            "a TMessage cannot be compressed with ROOT's pre-2005 algorithm: xrdroot "
            "writes zlib, LZMA, LZ4 and zstd blocks, so set the level on its own with "
            "SetCompressionLevel(level), or SetCompressionSettings(101) for ROOT's "
            "default, or 0 to store the message uncompressed."
        )
    name, _level = spelled(settings)
    return "zlib" if name is None else name


def _message_tree(buf: Buffer) -> Any:
    from io import BytesIO

    from ...file import Source
    from ...objects import read_tree
    from ..trees import wrap as wrap_tree

    return wrap_tree(read_tree(buf, Source(BytesIO(), "", True), ""))


def _message_chain(buf: Buffer) -> Any:
    """Read the descriptors without opening any of the referenced files."""
    from ...interp import _chain_element
    from ..trees import TChain

    _, end = buf.header()
    tree = _message_tree(buf)
    length = buf.i32()
    buf.i32()  # fNtrees
    if buf.u8():
        buf.take(8 * length)
    readers = {"TChainElement": _chain_element}
    record = {
        "TTree": {"TNamed": {"fName": tree.GetName(), "fTitle": tree.GetTitle()}},
        "fFiles": buf.objarray(readers),
        "fStatus": buf.tlist(readers),
    }
    buf.resume(end)
    return TChain._from_record(record)


def _tree_bytes(obj: Any, origin: int) -> bytes:
    """Keep the whole tree in the message, even if an ordinary basket would overflow."""
    from io import BytesIO

    from ...wmeasure import InlineTree
    from ...writer import create
    from ..trees import TChain

    with create(BytesIO(), compression=None) as out:
        if isinstance(obj, TChain):
            return bytes(obj._chain_record(out).root_payload(origin)[0])
        store = obj._store_if_writable("WriteObject")
        if store is None:
            store = obj.CloneTree()._store
        tree = store._made(out, obj.GetName(), obj.GetTitle(), "TTree", True)
        tree.only_at_cluster = True
        if store.slots:
            tree.extend(store.columns())
        else:
            tree._entries = store.entries
        buf = InlineTree(tree, origin)
        tree._tree_record(buf, origin)
        return bytes(buf.data)


class _AnyClass(dict[str, Any]):
    """What ``Buffer.any`` asks for a class name: how to read a message's object, whatever it is.

    A message carries no ``TStreamerInfo`` records - the reader is expected to have
    the dictionaries the sender had - so a class is laid out by the descriptions
    this kit commits in :data:`~.winfo.INFOS`, which are ROOT 6.40's own. A class
    those do not describe is stepped over by ``Buffer.any`` and comes back as its name.
    """

    #: The class asked for first, which is the object's own: those it holds come after.
    first = ""

    def get(self, name: Any, default: Any = None) -> Any:
        del default
        from .declared import catalogue_for, find_class, requested_object

        self.first = self.first or str(name)
        if name in LISTS:  # a collection, which streams itself and no description tells how
            return lambda buf: buf.tlist(self)
        if name in OBJECT_ARRAYS:
            return lambda buf: buf.objarray(self)
        if name in ("TTree", "TChain"):
            return _message_tree if name == "TTree" else _message_chain
        if name in INFOS:
            return reader_for(str(name), NOTHING_DECLARED)
        if find_class(name) is None and not name.startswith(("pair<", "std::pair<")):
            return None
        read = reader_for(name, catalogue_for(name, warn=False))
        return lambda buf: requested_object(read(buf), name)


#: The catalogue of a program that declared no class of its own, which is what a message's
#: objects are read by: every class in one is ROOT's, described in :data:`~.winfo.INFOS`.
NOTHING_DECLARED = Catalogue({})
#: The length byte a ``TString`` of so many characters or more is written with, its length after.
LONG_STRING = 255


def _made_of(name: str, found: Any) -> Any:
    """An object of the class ``name``, from what was read of it: this kit's own, one of
    ROOT's core classes from its members, or the members themselves."""
    from .declared import converted

    if name in OBJECT_ARRAYS:
        return converted(found, parse_type(f"{name}*"), None)
    made = wrap(dress(name, found))
    if made is not found:
        return made
    again = from_members(name, found)
    return found if again is None else again


def _is_number_s_place(target: Any) -> bool:
    """Is ``target`` where an ``Int_t &`` is to go, and not where text is?"""
    return isinstance(getattr(target, "value", None), int)


def _text_into(target: Any, text: str) -> None:
    """Put ``text`` where a caller handed a place for it: a cell, or a ``char`` array in place.

    A translated macro writes ``Recv(str, 32)`` and ``mess->ReadString(str, 64)``, so the
    string has to end up in the variable the macro reads next - a cell, whose ``.value``
    is the string, or the buffer a ``char name[20]`` is here, written into where it lies.
    """
    if hasattr(target, "value"):
        target.value = text
        return
    text_into(target, text)


def _bytes_of(source: Any, length: int | None) -> bytes:
    """The bytes a caller handed over, or those of text - and where a length counts it, the
    NUL that a ``char *`` to the text has at its end."""
    if not isinstance(source, (str, TString)):
        return bytes(source)[:length]
    text = str(source).encode("utf-8", "surrogateescape")
    return text if length is None else (text + b"\0")[:length]


def _bytes_into(target: Any, data: bytes) -> None:
    """Put ``data`` at the start of the memory a caller handed over, whatever it is an array of."""
    if isinstance(target, str):
        raise UnsupportedFeatureError(
            "TSocket::RecvRaw cannot fill a char array declared char name[n], which is text a "
            "macro's translation cannot change in place; pass it memory from new char[n]."
        )
    if hasattr(target, "value"):
        target.value = int.from_bytes(data, "little")
        return
    memoryview(target).cast("B")[: len(data)] = data


#: The socket options ``GetOption`` reads, by ``ESockOptions``'s number, as ``(level, option)``.
READABLE_OPTIONS = {
    ESockOptions.kSendBuffer: (_socket.SOL_SOCKET, _socket.SO_SNDBUF),
    ESockOptions.kRecvBuffer: (_socket.SOL_SOCKET, _socket.SO_RCVBUF),
    ESockOptions.kKeepAlive: (_socket.SOL_SOCKET, _socket.SO_KEEPALIVE),
    ESockOptions.kReuseAddr: (_socket.SOL_SOCKET, _socket.SO_REUSEADDR),
    ESockOptions.kOobInline: (_socket.SOL_SOCKET, _socket.SO_OOBINLINE),
    ESockOptions.kNoDelay: (_socket.IPPROTO_TCP, _socket.TCP_NODELAY),
}
#: The ones ``SetOption`` writes, which are the flags and neither buffer's size.
WRITABLE_OPTIONS = {
    ESockOptions.kKeepAlive: (_socket.SOL_SOCKET, _socket.SO_KEEPALIVE),
    ESockOptions.kReuseAddr: (_socket.SOL_SOCKET, _socket.SO_REUSEADDR),
    ESockOptions.kOobInline: (_socket.SOL_SOCKET, _socket.SO_OOBINLINE),
    ESockOptions.kNoDelay: (_socket.IPPROTO_TCP, _socket.TCP_NODELAY),
}


class _Characters(bytes):
    """The ``char *`` a message's buffer is: ``mess->Buffer() + n`` is what begins ``n`` on."""

    def __add__(self, other: Any) -> bytes:
        if isinstance(other, int):
            return _Characters(self[other:])
        return super().__add__(other)


class _CompressedPointer(CharBuffer):
    """``CompBuffer()``'s ``char *``: a movable pointer into the message's packed bytes."""

    _at: int

    def __new__(cls, packed: bytearray) -> _CompressedPointer:
        made: _CompressedPointer = np.frombuffer(packed, dtype=np.int8).view(cls)
        made._at = 0
        return made

    def __getitem__(self, index: Any) -> Any:
        return CharBuffer.__getitem__(self, self._at + int(index))

    def __setitem__(self, index: Any, value: Any) -> None:
        np.ndarray.__setitem__(self, self._at + int(index), value)

    def _take_bytes(self, width: int) -> bytes:
        """The next ``width`` bytes, moving the pointer past them, as ``frombuf`` does."""
        raw = np.ndarray.__getitem__(self, slice(self._at, self._at + width))
        self._at += width
        return bytes(raw)


def _message_header(raw: bytes) -> int | None:
    """The uncompressed length word, or ``None`` after ROOT's error for a bad frame."""
    if len(raw) < 3 * 4:
        report("Error", "TMessage::Uncompress", f"Compressed buffer too short ({len(raw)})")
        return None
    buflen = int(struct.unpack_from(">I", raw, 8)[0])
    if buflen < HEADER:
        report(
            "Error",
            "TMessage::Uncompress",
            f"Uncompressed buffer length too short ({buflen})",
        )
        return None
    buf = raw[12:]
    if len(buf) < ZIP_HEADER or _unzip_header_fields(buf[:ZIP_HEADER]) is None:
        report("Error", "TMessage::Uncompress", "Inconsistency found in header (nin=0, nbuf=0)")
        return None
    return buflen


def _message_chunk(
    buf: bytes, at: int, nbytes_remain: int, objlen_remain: int
) -> tuple[bytes | None, int, int]:
    """One block's bytes, source length and target length, or ``None`` at a refusal."""
    fields = _unzip_header_fields(buf[at : at + ZIP_HEADER])
    if fields is None:
        return None, 0, 0
    nin, nbuf = fields
    if nin > nbytes_remain or nbuf > objlen_remain:
        return None, nin, nbuf
    try:
        chunk = decompress(buf[at : at + nin], nbuf)
    except Exception:
        return None, nin, nbuf
    return chunk, nin, nbuf


def _message_blocks(buf: bytes, buflen: int) -> tuple[bytearray, int, int, int, int, int]:
    """Unpack the frame's blocks and report how far they got."""
    out = bytearray()
    at = 0
    noutot = 0
    nout = 0
    nin = 0
    nbuf = 0
    objlen_remain = buflen - HEADER
    nbytes_remain = len(buf)
    while nbytes_remain >= ZIP_HEADER:
        chunk, nin, nbuf = _message_chunk(buf, at, nbytes_remain, objlen_remain)
        if chunk is None:
            nout = 0
            break
        nout = len(chunk)
        if not nout:
            break
        out += chunk
        noutot += nout
        if noutot >= buflen - HEADER:
            break
        at += nin
        nbytes_remain -= nin
        objlen_remain -= nout
    return out, noutot, nout, nin, nbuf, objlen_remain


class TMessage:
    """``TMessage``: one message, put together and taken apart the way ROOT does it.

    A message is a length word, a word of its kind, and its payload: a string, an
    object, or the numbers a ``Send`` wrote. :meth:`WriteObject` puts one in and
    :meth:`ReadObject` takes it out again, and the file writer's own bytes go
    between them - so a ``TH1F`` arrives as the `Histogram` a file of it would
    have given, bin contents, name and title included.

    :meth:`Compress` makes the second copy ROOT sends when a level is set:
    ``[length][kind | kMESS_ZIP][the uncompressed length][ROOT's blocks]``.
    """

    __slots__ = ("_came", "_class", "_compress", "_data", "_evolution", "_packed", "_pos",
                 "_reading", "_saved", "_what")  # fmt: skip

    def __init__(self, what: Any = kMESS_ANY, bufsize: Any = 0) -> None:
        del bufsize  # ROOT's initial capacity: a Python bytearray grows by itself
        self._what = int(what) & 0xFFFFFFFF
        self._data = bytearray()
        self._pos = 0
        #: Was it received, and so is read? One made by a program is written.
        self._reading = False
        #: How many bytes of it came over a connection.
        self._came = 0
        self._compress = 0
        self._packed: bytearray | None = None
        self._class: str | None = None
        self._saved: tuple[bytearray, str | None] | None = None
        #: Whether the descriptions of the classes written are to go along, as
        #: ``EnableSchemaEvolutionForAll(True)`` asks. This kit sends none: ROOT's
        #: reader has its own dictionaries, and so has this one.
        self._evolution = False

    def __repr__(self) -> str:
        return f"<TMessage {self._what} of {self._size()} bytes>"

    # -- what it is ----------------------------------------------------------

    def What(self) -> int:
        """The kind of message this is: ``kMESS_OBJECT``, ``kMESS_STRING``, 0 for any."""
        return self._what

    def SetWhat(self, what: Any) -> None:
        self._what = int(what) & 0xFFFFFFFF
        self._packed = None

    def Reset(self, what: Any = None) -> None:
        """Empty it, to be used for the next message, keeping its kind unless one is given."""
        if what is not None:
            self.SetWhat(what)
        self._saved = (self._data, self._class)
        self._data = bytearray()
        self._pos = 0
        self._packed = None
        self._class = None

    def SetReadMode(self) -> None:
        """Reset rewinds ROOT's buffer. Switching to reading exposes the previous bytes."""
        if self._saved is not None and not self._data:
            self._data, self._class = self._saved
        self._saved = None
        self._reading = True
        self._pos = 0

    def SetWriteMode(self) -> None:
        self._saved = None
        self._reading = False
        self._pos = len(self._data)

    def IsReading(self) -> bool:
        return self._reading

    def IsWriting(self) -> bool:
        return not self._reading

    def Length(self) -> int:
        """``Length``: how far into its buffer the message has been written - or read.

        ROOT's answer is where the cursor is, the two words of the header counted: the whole
        length of a message being written, and of one received, how much has been read - which
        is how a macro finds the bytes after what it has read, ``mess->Buffer() +
        mess->Length()``.
        """
        return HEADER + (self._pos if self._reading else len(self._data))

    def _size(self) -> int:
        """How long the message is on the wire, in bytes, before any compression."""
        return HEADER + len(self._data)

    def _arrived(self) -> int:
        """What ``TSocket::Recv`` answers for the message: the bytes that came after the length
        word, which are fewer than it holds where they came compressed."""
        return max(self._came, 1)

    def CompLength(self) -> int:
        """How long the compressed form is, or ``0`` when it has none."""
        return 0 if self._packed is None else len(self._packed)

    def CompBuffer(self) -> _CompressedPointer | None:
        """``CompBuffer``: a ``char *`` at the packed bytes, or ``None`` when not packed."""
        return None if self._packed is None else _CompressedPointer(self._packed)

    def Buffer(self) -> bytes:
        """``Buffer``: the whole message as it goes uncompressed - its length, its kind, and
        the payload - which is what :meth:`Length` counts from the beginning of."""
        return _Characters(struct.pack(">II", self._size() - 4, self._what) + bytes(self._data))

    def BufferSize(self) -> int:
        """``BufferSize``: how many bytes the buffer holds, and none beyond them that are not
        used yet, which ROOT's may."""
        return self._size()

    def SetBufferOffset(self, offset: int = 0) -> None:
        """``SetBufferOffset``: read on from so many bytes into :meth:`Buffer`."""
        self._pos = max(int(offset) - HEADER, 0)

    def WriteBuf(self, data: Any, length: Any = None) -> None:
        """``WriteBuf``: bytes as they are, with nothing said of how many."""
        self._data += bytes(memoryview(data).cast("B")[: None if length is None else int(length)])
        self._packed = None
        self._pos = len(self._data)

    def GetClass(self) -> Any:
        """The class of the object in the message as ``TClass``, or ``None`` if it holds none.

        A message being written has none: ROOT sets ``fClass`` when a message is
        read, from the name in front of the object, which is what this answers with.
        """
        if self._class is None:
            return None
        from .reflection import TClass

        return TClass.GetClass(self._class)

    def EnableSchemaEvolution(self, enable: Any = True) -> None:
        """Note whether class descriptions should go along; this kit sends none either way."""
        self._evolution = bool(enable)

    def UsesSchemaEvolution(self) -> bool:
        return self._evolution

    def EnableSchemaEvolutionForAll(self, enable: Any = True) -> None:
        """ROOT's static switch, which ``TMessage::EnableSchemaEvolutionForAll`` sets.

        This kit writes no class descriptions into a message whatever it says - ROOT's
        reader knows its classes, and this one reads them by ROOT 6.40's own layouts -
        so the switch is kept for a script that asks, and changes nothing.
        """
        TYPEWIDE[0] = bool(enable)

    def UsesSchemaEvolutionForAll(self) -> bool:
        return TYPEWIDE[0]

    # -- the objects in it ---------------------------------------------------

    def WriteObject(self, obj: Any) -> None:
        """Put ``obj`` in, as ``TBufferFile::WriteObjectAny`` writes one.

        A byte count and the class's name go first, then the bytes a key of a file
        would hold. A second object of a class already written is a reference back
        to the first spelling of the name, which is why the count is taken from a
        buffer whose positions are the message's own.
        """
        from ...wdobjects import write_instance
        from ..trees import TTree
        from .declared import payload_of

        buf = WBuffer(origin=HEADER + len(self._data))
        if isinstance(obj, TTree) and obj.ClassName() in ("TTree", "TChain"):
            classname = obj.ClassName()
            at = buf.tag(classname)
            buf.raw(_tree_bytes(obj, buf.origin + len(buf.data)))
        elif (record := payload_of(obj)) is not None:
            classname = record.classname
            at = buf.tag(classname)
            write_instance(buf, record.instance, record.catalogue)
        else:
            classname, payload, _used = _payload(recorded(obj))
            at = buf.tag(classname)
            buf.raw(payload)
        buf.end(at)
        self._data += buf.data
        self._class = classname
        self._packed = None
        self._pos = len(self._data)

    def ReadObject(self, cls: Any = None) -> Any:
        """The object in the message, read the way ``ReadObject`` reads one.

        ``cls`` is ROOT's argument - the class the object is expected to be - and
        what comes back is that object as this kit has it: a ``TH1F`` is a ``TH1F``,
        as a ``TFile.Get`` of one is, and an object whose class this kit makes
        nothing of comes back as the members it was written with.
        """
        del cls  # the class in the stream is the one the object is read by
        return self._read_object()

    def ReadObjectAny(self, cls: Any = None) -> Any:
        """The same object, read by whatever class the stream names: ``ReadObjectAny``."""
        del cls
        return self._read_object()

    def _read_object(self) -> Any:
        """Read the object at the cursor, and leave the cursor after it."""
        if self._pos >= len(self._data):
            return None
        buf = Buffer(bytes(self._data), HEADER)
        buf.pos = HEADER + self._pos
        classes = _AnyClass()
        found = buf.any(classes)
        self._pos = buf.pos - HEADER
        from ..trees import TTree

        if isinstance(found, TTree):
            self._class = found.ClassName()
            return found
        name = getattr(found, "classname", "") or classes.first or self._class or ""
        if name:
            self._class = name
        return found if not name else _made_of(name, found)

    # -- the numbers and strings in it ---------------------------------------

    def WriteInt(self, value: Any) -> None:
        """A number, four bytes big-endian, as ``TBuffer::WriteInt`` writes one."""
        self._data += struct.pack(">i", int(value))
        self._packed = None
        self._pos = len(self._data)

    def ReadInt(self, target: Any = None) -> int:
        """The number at the cursor, which the cursor then passes - and which ``target``, the
        place ``ReadInt(Int_t &i)`` is handed, is given too."""
        return self._number(">i", target)

    def WriteLong64(self, value: Any) -> None:
        """A number of eight bytes, as ``TBufferFile::WriteLong64`` writes one."""
        self._data += struct.pack(">q", int(value))
        self._packed = None
        self._pos = len(self._data)

    def ReadLong64(self, target: Any = None) -> int:
        """The eight-byte number at the cursor, also put in ``target`` if one is given."""
        return self._number(">q", target)

    def _number(self, layout: str, target: Any) -> int:
        value = int(struct.unpack_from(layout, self._data, self._pos)[0])
        self._pos += struct.calcsize(layout)
        if target is not None:
            store(target, value)
        return value

    def WriteTString(self, text: Any) -> None:
        """A ``TString`` as its streamer writes one: a length - a byte, or 255 and four more
        for one of 255 characters or longer - and its characters."""
        data = str(text).encode("utf-8", "surrogateescape")
        long = len(data) >= LONG_STRING
        self._data += struct.pack(">BI", LONG_STRING, len(data)) if long else bytes([len(data)])
        self._data += data
        self._packed = None
        self._pos = len(self._data)

    def ReadTString(self, target: Any = None) -> str:
        """The ``TString`` at the cursor, also put in the ``TString`` ``target`` if given."""
        length = self._data[self._pos]
        self._pos += 1
        if length == LONG_STRING:
            length = self._number(">I", None)
        text = bytes(self._data[self._pos : self._pos + length])
        self._pos += length
        found = text.decode("utf-8", "surrogateescape")
        if target is not None:
            target.assign(found)
        return found

    def WriteString(self, text: Any) -> None:
        """A string as ``TBufferFile::WriteString`` writes one: its characters and a NUL.

        ROOT's bare ``WriteString`` writes no length - the NUL is what ends it, and
        ``ReadString`` reads until it finds one. A ``TString`` member of an object is
        written by its streamer instead, with a length, which is the file writer's job.
        """
        self._data += str(text).encode("utf-8", "surrogateescape") + b"\x00"
        self._packed = None
        self._pos = len(self._data)

    def ReadString(self, target: Any = None, maxlen: Any = None) -> str:
        """The string at the cursor, which the cursor then passes - its NUL and all.

        ``target`` and ``maxlen`` are ROOT's ``ReadString(char *out, Ssiz_t max)``.
        Python is given the string back instead of having it copied into a buffer,
        so the first argument may be the maximum length on its own: ``ReadString(64)``.
        A ``target`` a translated macro hands over is a cell, which is given the text
        as well, since that is where the macro reads it next.
        """
        limit = target if maxlen is None and isinstance(target, int) else maxlen
        end = self._data.find(b"\x00", self._pos)
        stop = len(self._data) if end < 0 else end
        text = bytes(self._data[self._pos : stop]).decode("utf-8", "surrogateescape")
        self._pos = len(self._data) if end < 0 else end + 1
        if limit:
            text = text[: max(int(limit) - 1, 0)]
        if target is not None and not isinstance(target, int):
            _text_into(target, text)
        return text

    # -- compression ---------------------------------------------------------

    def GetCompressionSettings(self) -> int:
        """The setting as it stands: ``algorithm * 100 + level``, or ``-1`` for none."""
        return -1 if self._compress < 0 else self._compress

    def GetCompressionLevel(self) -> int:
        return -1 if self._compress < 0 else self._compress % 100

    def GetCompressionAlgorithm(self) -> int:
        return -1 if self._compress < 0 else self._compress // 100

    def SetCompressionSettings(self, settings: Any = COMPRESSED_DEFAULT) -> None:
        self._compress = int(settings)
        self._packed = None

    def SetCompressionLevel(self, level: Any = LOWEST_LEVEL) -> None:
        """Set the level, keeping the algorithm already chosen, as ``TMessage`` does."""
        kept = max(0, min(int(level), 99))
        chosen = _algorithm_number(self._compress)
        self.SetCompressionSettings(100 * chosen + kept)

    def SetCompressionAlgorithm(self, algorithm: Any = GLOBAL_ALGORITHM) -> None:
        """Set the algorithm, keeping the level already chosen, as ``TMessage`` does."""
        kept = self._compress % 100 if self._compress >= 0 else LOWEST_LEVEL
        self.SetCompressionSettings(100 * _algorithm_number(algorithm) + kept)

    def Compress(self) -> int:
        """Compress the payload as ``TMessage::Compress`` does, and say whether it did.

        ``0`` when there was nothing to do or it was done, ``-1`` when the blocks
        come out no shorter than the message - which ROOT takes as the sign to send
        it as it stands. A message of 256 bytes or fewer is never worth a header.
        """
        if self.GetCompressionLevel() <= 0:
            self._packed = None
            return 0
        if self._size() <= SMALLEST_COMPRESSED:
            return 0
        setting = self.GetCompressionSettings()
        blocks = compress(bytes(self._data), _algorithm(setting), self.GetCompressionLevel())
        if len(blocks) >= len(self._data):
            self._packed = None
            return -1
        self._packed = bytearray(
            struct.pack(
                ">III", HEADER + len(blocks), (self._what | kMESS_ZIP) & 0xFFFFFFFF, self._size()
            )
            + blocks
        )
        return 0

    def Uncompress(self) -> int:
        """``Uncompress``: unzip the packed form back into the message's payload.

        Answers ``0`` when the blocks unwrapped to the length the compressed header
        promised, and ``-1`` when there is no packed form or they did not, reporting
        ROOT's own numbers in the latter case.
        """
        if self._packed is None or not (self._what & kMESS_ZIP):
            return -1
        raw = bytes(self._packed)
        buflen = _message_header(raw)
        if buflen is None:
            return -1
        out, noutot, nout, nin, nbuf, objlen_remain = _message_blocks(raw[12:], buflen)
        if noutot != buflen - HEADER:
            report(
                "Error",
                "TMessage::Uncompress",
                f"buflen = {buflen}, objlenRemain = {objlen_remain}, noutot = {noutot}, "
                f"nout={nout}, nin={nin}, nbuf={nbuf}",
            )
            return -1
        self._what &= ~kMESS_ZIP
        self._compress = 1
        self._data = bytearray(out)
        self._pos = 0
        self._reading = True
        self._packed = None
        return 0

    def _wire(self) -> bytes:
        """The bytes a socket sends: the length of what follows, the kind, and the payload."""
        if self._packed is not None:
            return bytes(self._packed)
        return self.Buffer()

    @classmethod
    def _received(cls, body: bytes) -> TMessage:
        """The message a socket read: its kind and its payload, uncompressed if it came so."""
        if len(body) < 4:
            raise FormatError(f"a message of {len(body)} bytes has no room for its kind")
        what = struct.unpack_from(">I", body)[0]
        made = cls(what & ~kMESS_ZIP)
        made._reading, made._came = True, len(body)
        payload = body[4:]
        if what & kMESS_ZIP:
            made._unpack(payload)
        else:
            made._data += payload
        made._reading = True
        made._note_class()
        return made

    def _unpack(self, payload: bytes) -> None:
        """Undo ``Compress``: the length it was, and ROOT's blocks read back."""
        if len(payload) < 4:
            raise FormatError("a compressed message has no room for the length it was")
        total = struct.unpack_from(">I", payload)[0]
        if total < HEADER:
            raise FormatError(f"a compressed message says it held {total} bytes, too few")
        self._compress = 1
        self._data += decompress(payload[4:], total - HEADER)

    def _note_class(self) -> None:
        """Note the class the object names, as ROOT's reader does when it makes a message."""
        if self._what != kMESS_OBJECT or not self._data:
            return
        buf = Buffer(bytes(self._data), HEADER)
        word = buf.u32()
        if word & BYTE_COUNT_MASK:
            word = buf.u32()
        self._class = buf.cstring() if word == NEW_CLASS_TAG else None


#: ``TMessage::fgEvolution``: whether class descriptions go along with every message.
TYPEWIDE = [False]


def _algorithm_number(algorithm: Any) -> int:
    """A compression algorithm ROOT has, with any other number taken as the global default."""
    number = int(algorithm)
    return GLOBAL_ALGORITHM if number < 0 or number >= UNDEFINED_ALGORITHM else number


class _NoSocket:
    """What ``TMonitor.Select`` gives back when nothing came in time: ROOT's ``(TSocket*)-1``.

    ROOT compares the answer with that cast pointer - a macro asks
    ``if ((s = mon->Select(20)) != (TSocket*)-1)`` - so the answer has to compare
    equal to ``-1``, be false in a condition, and not be mistakable for a socket.
    One object of this class does all three.
    """

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        if other is self or other is None or other == -1:
            return True
        # a translated ``(TSocket *)-1`` is the runtime's pointer to that number, which
        # is how ROOT's own macros compare a wait's answer: ``if (s != (TSocket*)-1)``
        return getattr(other, "_address", None) == -1

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    def __hash__(self) -> int:
        return hash(-1)

    def __bool__(self) -> bool:
        return False

    def __int__(self) -> int:
        return -1

    def __repr__(self) -> str:
        return "<no socket>"


#: The one answer ``TMonitor.Select`` gives when the wait ran out.
kNoSocket = _NoSocket()


# ---- sockets ----------------------------------------------------------------


def _still_there(connected: Any) -> bool:
    """Whether a connection just accepted still has a caller at its other end.

    A caller that closed before its connection was accepted leaves an end that can only
    answer end-of-file: nothing to read now and nothing ever to come. What it did send
    first is still queued, and a peek leaves it there, so a caller that spoke and went
    is one still to serve.
    """
    try:
        connected.setblocking(False)
        try:
            return bool(connected.recv(1, _socket.MSG_PEEK))
        except BlockingIOError:  # an open connection with nothing said yet
            return True
        finally:
            connected.setblocking(True)
    except OSError:  # a reset connection: as gone as one that said goodbye
        return False


def _address_of(connected: Any, peer: bool) -> TInetAddress:
    """What ``TInetAddress`` says of one end of a socket ROOT has connected.

    A loopback number is known by the name ``localhost``, as ROOT answers, and a
    local socket - which names a path rather than an address, or none at all - by the
    empty one ROOT gives it.
    """
    try:
        found = connected.getpeername() if peer else connected.getsockname()
    except OSError:
        return TInetAddress()
    if isinstance(found, str) or not found or not found[0]:
        return TInetAddress(EMPTY_ADDRESS, LOCAL_PORT, UNKNOWN_HOST, valid=True)
    host, port = str(found[0]), int(found[1])
    name = LOOPBACK_NAME if host.startswith("127.") else host
    return TInetAddress(host, port, name, valid=True)


def _unreached(where: Any) -> TInetAddress:
    """The address of a server that did not answer: its number, if it has one, and no port."""
    try:
        number = _socket.gethostbyname(where[0]) if isinstance(where, tuple) else EMPTY_ADDRESS
    except OSError:  # a host no one knows: the empty address a socket starts with
        return TInetAddress()
    if number == EMPTY_ADDRESS:
        return TInetAddress(EMPTY_ADDRESS, LOCAL_PORT, UNKNOWN_HOST)
    name = LOOPBACK_NAME if number.startswith("127.") else str(where[0])
    return TInetAddress(number, LOCAL_PORT, name, valid=True)


class TSocket:
    """``TSocket``: one connection, ROOT's messages going both ways over it.

    ``Send`` wraps what it is given in a message of the kind asked for and writes
    the whole wire form in one go; ``Recv`` reads one back. Neither invents an
    encoding: a ``TMessage``'s bytes are ROOT's, so a ROOT program is on the other
    end of this as readily as another ``xrdroot`` one is.

    A connection that cannot be made leaves the socket invalid rather than raising,
    as ROOT's does - ``if (!sock->IsValid())`` is the test a script makes.
    """

    #: ``TSocket::EInterest``: what a monitor watches a socket for.
    kRead = 1
    kWrite = 2

    #: The name of ROOT's class, which ``Class()`` and ``IsA()`` report. ROOT's ``TSocket``
    #: is a ``TNamed``; this kit's socket is not an object that can be named or drawn, but a
    #: macro that asks what it is - ``s->IsA() == TServerSocket::Class()`` - gets ROOT's answer.
    ROOT_CLASS = "TSocket"
    #: What carries it: a connection.
    KIND = _socket.SOCK_STREAM

    __slots__ = (
        "_address",
        "_compress",
        "_local",
        "_received",
        "_sent",
        "_socket",
        "_tcpwindowsize",
        "_used",
    )

    def __init__(
        self,
        host: Any = "",
        port: Any = None,
        tcpwindowsize: Any = -1,
        address: Any = None,
    ) -> None:
        del address  # ROOT's choice of IPv4 or IPv6: this kit connects by name
        self._start(None)
        self._tcpwindowsize = int(tcpwindowsize)
        self._reach(host, port)

    def _reach(self, host: Any, port: Any) -> None:
        """Connect to a host's port, or service, or to a path - whichever was named."""
        if port is None and "/" in str(host):
            self._connect(_socket.AF_UNIX, str(host))
            return
        if port is None:
            raise UnsupportedFeatureError(
                f"TSocket({host!r}) names neither a port to connect to nor a path with a / "
                'in it: pass TSocket("host", port) or TSocket("/tmp/socket").'
            )
        number = _port_number(port)
        if number >= 0:
            self._connect(_socket.AF_INET, (_host_name(host), number))

    def __repr__(self) -> str:
        state = "closed" if self._socket is None else f"connected to {self._address}"
        return f"<TSocket {state}, {self._sent} sent, {self._received} received>"

    @classmethod
    def _adopt(cls, connected: Any) -> TSocket:
        """A ``TSocket`` over a connection a server has already accepted."""
        made = cls.__new__(cls)
        made._tcpwindowsize = -1
        made._start(connected)
        return made

    def _start(self, connected: Any) -> None:
        """Take up a connection - or none, for a socket that could not be made."""
        self._socket = connected
        self._sent = 0
        self._received = 0
        self._compress = 0
        self._used = time.time()
        self._address = _address_of(connected, True) if connected else TInetAddress()
        self._local = _address_of(connected, False) if connected else TInetAddress()

    def _connect(self, family: int, where: Any) -> None:
        """Connect to a port or to a path, leaving the socket invalid if it will not answer."""
        made = _socket.socket(family, self.KIND)
        try:
            made.connect(where)
        except OSError:  # ROOT's own answer: an invalid socket, and no raised error
            made.close()
            self._address = _unreached(where)
            return
        self._start(made)

    # -- what it is ----------------------------------------------------------

    def IsValid(self) -> bool:
        return self._socket is not None

    def ClassName(self) -> str:
        return self.ROOT_CLASS

    def IsA(self) -> Any:
        """``IsA``: the ``TClass`` of this socket, as a ROOT object answers with its class."""
        from .reflection import TClass

        return TClass(self.ROOT_CLASS, type(self))

    @classmethod
    def Class(cls) -> Any:
        """``TSocket::Class()``: the class a macro compares ``IsA()`` with."""
        from .reflection import TClass

        return TClass(cls.ROOT_CLASS, cls)

    def GetDescriptor(self) -> int:
        """The number the operating system knows this connection by, or ``-1``."""
        return -1 if self._socket is None else int(self._socket.fileno())

    def GetInetAddress(self) -> TInetAddress:
        """The address at the other end of this connection."""
        return self._address

    def GetLocalInetAddress(self) -> TInetAddress:
        return self._local

    def GetBytesSent(self) -> int:
        return self._sent

    def GetBytesRecv(self) -> int:
        return self._received

    def GetTcpWindowSize(self) -> int:
        """The window size asked for when the connection was made, which the system keeps."""
        return self._tcpwindowsize

    def Select(self, interest: Any = kRead, timeout: Any = -1) -> int:
        """``Select``: wait until the socket can be read or written, at most so many
        milliseconds: ``1`` once it can, ``0`` when the wait ran out, ``-1`` if it is closed."""
        if self._socket is None:
            return -1
        readable, writable = _waited([(self, int(interest))], _seconds(timeout))
        return int(bool(readable or writable))

    def Close(self, option: Any = "") -> None:
        """``Close``: the connection given up. A second call leaves it as it was."""
        del option
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def _destruct(self) -> None:
        """``~TSocket``, which C++ runs as the socket's scope ends."""
        self.Close()

    def _selectable(self) -> Any:
        """The object ``select`` waits on, so that a monitor can watch this socket."""
        return self._socket

    def Touch(self) -> None:
        """Note that the socket was used just now, which ``GetActive`` measures idleness by."""
        self._used = time.time()

    # -- compression ---------------------------------------------------------

    def GetCompressionSettings(self) -> int:
        return -1 if self._compress < 0 else self._compress

    def GetCompressionLevel(self) -> int:
        return -1 if self._compress < 0 else self._compress % 100

    def GetCompressionAlgorithm(self) -> int:
        return -1 if self._compress < 0 else self._compress // 100

    def SetCompressionSettings(self, settings: Any = COMPRESSED_DEFAULT) -> None:
        """Compress every message sent from here on with this setting, as ROOT does."""
        self._compress = int(settings)

    def SetCompressionLevel(self, level: Any = LOWEST_LEVEL) -> None:
        kept = max(0, min(int(level), 99))
        self._compress = 100 * _algorithm_number(self._compress) + kept

    def SetCompressionAlgorithm(self, algorithm: Any = GLOBAL_ALGORITHM) -> None:
        kept = self._compress % 100 if self._compress >= 0 else LOWEST_LEVEL
        self._compress = 100 * _algorithm_number(algorithm) + kept

    # -- options -------------------------------------------------------------

    def GetOption(self, option: Any, value: Any = None) -> Any:
        """One of the socket's options, as the system keeps it.

        ROOT answers into an ``int &`` and says whether it did. Python is given the
        number back instead - or, when a one-slot list is passed, has it put there
        and is told ``True``, which is the shape a translated macro uses.
        """
        if self._socket is None:
            return False if value is not None else 0
        found = READABLE_OPTIONS.get(int(option))
        if found is None:
            raise UnsupportedFeatureError(
                f"socket option {option} is not one this kit reads: it reads kSendBuffer, "
                "kRecvBuffer, kKeepAlive, kReuseAddr, kOobInline and kNoDelay, and how many "
                "bytes are waiting is what TMonitor.Select is for."
            )
        got = int(self._socket.getsockopt(*found))
        if value is None:
            return got
        store(value, got)
        return True

    def SetOption(self, option: Any, value: Any) -> bool:
        """Set one of the socket's options, and say whether it was set."""
        if self._socket is None:
            return False
        found = WRITABLE_OPTIONS.get(int(option))
        if found is None:
            raise UnsupportedFeatureError(
                f"socket option {option} is not one this kit sets: it sets kKeepAlive, "
                "kReuseAddr, kOobInline and kNoDelay, and a buffer's size is the "
                "system's to choose."
            )
        self._socket.setsockopt(*found, int(value))
        return True

    # -- sending -------------------------------------------------------------

    def Send(self, mess: Any, kind: Any = None) -> int:
        """Write one message, and answer how many bytes of it went - ROOT's own ``Send``.

        What is sent is a ``TMessage`` whole; a string, wrapped in a message of the
        kind given - ``kMESS_STRING`` unless another is named; or a number, either as
        a message of that kind with nothing in it (``Send(kind)``) or as the status
        of a message of the kind beside it (``Send(status, kind)``).
        """
        message = self._message_for(mess, kind)
        sent = self._send(message)
        if isinstance(mess, str) and sent > 0:
            return sent - 4  # ROOT leaves the kind's word out as well, of a string and no other
        return sent

    def _send(self, message: TMessage) -> int:
        """Write a message, compressed by the socket's setting where it has none of its own.

        A socket that reached nobody gives up first, as ROOT's does, so the message has no
        compressed length to ask for afterwards.
        """
        if not self.IsValid():
            return -1
        if self.GetCompressionLevel() > 0 and message.GetCompressionLevel() == 0:
            message.SetCompressionSettings(self.GetCompressionSettings())
        if message.GetCompressionLevel() > 0:
            message.Compress()
        return self._put(message)

    def _message_for(self, mess: Any, kind: Any) -> TMessage:
        """The message ``Send`` was given, or the one the kind and the payload make of it."""
        if isinstance(mess, TMessage):
            return mess
        message = TMessage(kMESS_STRING if kind is None else int(kind))
        if isinstance(mess, str):
            message.WriteString(mess)
        elif isinstance(mess, int) and kind is None:
            message.SetWhat(mess)
        elif isinstance(mess, int):
            message.WriteInt(mess)
        else:
            raise UnsupportedFeatureError(
                f"a {type(mess).__name__} is not something TSocket.Send sends: it takes a "
                "TMessage, a string, or a number - the kind of an empty message, or the "
                "status inside one - and SendObject for an object."
            )
        return message

    def SendObject(self, obj: Any, kind: Any = kMESS_OBJECT) -> int:
        """Send one object, its class and its bytes, in a message of the kind given."""
        message = TMessage(kMESS_OBJECT if kind is None else int(kind))
        message.WriteObject(obj)
        return self._put(message)

    def SendRaw(self, buffer: Any, length: Any = None, opt: Any = ESendRecvOptions.kDefault) -> int:
        """Write bytes as they are, with no framing at all: ROOT's ``SendRaw``."""
        cost = ESendRecvOptions.kDefault
        if int(opt) != cost:
            raise UnsupportedFeatureError(
                "an out-of-band or non-blocking SendRaw is not something this kit does: "
                "pass ESendRecvOptions.kDefault, and wait for a socket with TMonitor "
                "rather than writing to it without one."
            )
        data = _bytes_of(buffer, None if length is None else int(length))
        sent = self._write(data)
        self._count(sent=max(sent, 0))
        return sent

    def _count(self, sent: int = 0, received: int = 0) -> None:
        """Note how many bytes crossed, which ``GetBytesSent`` and ``GetBytesRecv`` answer."""
        self._sent += sent
        self._received += received

    def _write_message(self, wire: bytes) -> int:
        """Write a message's wire form: in one go, where one connection carries it all."""
        return self._write(wire)

    def _put(self, message: TMessage) -> int:
        """Write one message's wire form, and answer how much of it went."""
        sent = self._write_message(message._wire())
        if sent < 0:
            return -1
        self._count(sent=sent)
        self.Touch()
        if message.What() & kMESS_ACK and not self._acknowledged():
            return -1
        return sent - 4  # the length word, which ROOT does not count

    def _acknowledged(self) -> bool:
        """Wait for the ``ok`` that a message asking to be acknowledged is answered with, and
        say whether the other end was still there to send it."""
        got = self._read(2)
        self._count(received=len(got))
        if len(got) < 2:
            return False
        if got != b"ok":
            raise FormatError(f"a message asked to be acknowledged and was answered {got!r}")
        return True

    def _write(self, data: bytes) -> int:
        """Write it all, or answer ``-1`` as ROOT does when the connection is gone."""
        if self._socket is None:
            return -1
        try:
            self._socket.sendall(data)
        except OSError:
            return -1
        return len(data)

    # -- receiving -----------------------------------------------------------

    def Recv(self, size: Any = None, maxlen: Any = None, kind: Any = None) -> Any:
        """Read one message, and answer it as ``TMessage`` - the way PyROOT's binding answers.

        ``Recv(64)`` is ROOT's ``Recv(char *mess, Int_t max)``: the string of a string
        message, cut to ``max - 1`` characters. Anything else is the message itself,
        and ``None`` when the other end closed or no whole message came.

        A translated macro hands over the places for what is read, and is answered with the
        number of bytes read - ``-1`` for a closed connection - as C++ is: ``Recv(str, 64)``,
        ``-1`` too for a message of another kind, which is what
        ``if (s->Recv(req, sizeof(req)) <= 0)`` tests; ``Recv(str, 64, kind)`` for one of any
        kind; ``Recv(status, kind)`` for what ``Send(status, kind)`` sent; and ``Recv(mess)``.
        """
        message = self._read_message()
        if maxlen is not None:
            return self._received_into(message, size, maxlen, kind)
        if size is None:
            return message
        if isinstance(size, int):
            text = message is not None and message.What() == kMESS_STRING
            return message.ReadString(None, size) if text else None
        store(size, message)
        return -1 if message is None else message._arrived()

    def _received_into(self, message: Any, target: Any, second: Any, kind: Any) -> int:
        """Put a message where ``Recv``'s two or three places say, and count its bytes."""
        if message is None:
            return -1
        if kind is None and _is_number_s_place(target):
            store(second, message.What())
            store(target, message.ReadInt())
            return int(message._arrived())
        if kind is None and message.What() != kMESS_STRING:
            return -1
        if kind is not None:
            store(kind, message.What())
        text = message.ReadString(None, int(getattr(second, "value", second)))
        if not isinstance(target, int):
            _text_into(target, text)
        return int(message._arrived())

    def _read_message(self) -> Any:
        """One whole message off the connection, the class descriptions stepped over."""
        while True:
            head = self._read(4)
            if len(head) < 4:
                return None
            body = self._read(struct.unpack(">I", head)[0])
            if len(body) < struct.unpack(">I", head)[0]:
                return None
            self._count(received=4 + len(body))
            message = TMessage._received(body)
            if message.What() in (kMESS_STREAMERINFO, kMESS_PROCESSID):
                # ROOT sends these before an object of a class the other end has not had
                # described, and before one a TRef may name. This kit reads a message's
                # classes by the descriptions it commits, so both are stepped over.
                continue
            if message.What() & kMESS_ACK:
                self._count(sent=2)
                self._write(b"ok")
                message.SetWhat(message.What() & ~kMESS_ACK)
            self.Touch()
            return message

    #: What ``RecvRaw`` answers when the connection ended before all of it came.
    ENDED = 0

    def RecvRaw(self, buffer: Any, length: Any = None) -> Any:
        """Read bytes as they are, with no framing at all: ROOT's ``RecvRaw``.

        ``RecvRaw(n)`` gives Python the bytes. Handed a place to put them - a bytearray, or
        the ``char *`` of a translated macro - and a ``length``, it fills that and answers as
        ROOT does: how many bytes came, ``0`` for a connection that ended before they all
        had, and ``-1`` where there is none.
        """
        place = not isinstance(buffer, int)
        count = int(length or 0) if place else int(buffer)
        got = self._read(count)
        self._count(received=len(got))
        if not place:
            return got
        _bytes_into(buffer, got)
        if self._socket is None:
            return -1
        return count if len(got) == count else self.ENDED

    def _read(self, size: int) -> bytes:
        """Exactly ``size`` bytes, or fewer when the connection closes first."""
        if self._socket is None:
            return b""
        got = bytearray()
        while len(got) < size:
            try:
                chunk = self._socket.recv(size - len(got))
            except OSError:
                break
            if not chunk:
                break
            got += chunk
        return bytes(got)


class TServerSocket:
    """``TServerSocket``: a TCP port this program holds open, and the address it is bound to.

    The arguments are ROOT's: the port (``0`` for a free one, negative for no bind at all),
    whether the address may be reused by the next program to want it, the listen backlog, the
    window size - which the standard library has no call for and is kept - and the bind
    option, which says whether every interface is bound or the loopback alone.
    """

    #: ``TServerSocket::kDefaultBacklog``: how many connections may wait, as ROOT has it.
    kDefaultBacklog = 10

    #: The name of ROOT's class. ROOT's ``TServerSocket`` derives from ``TSocket``; here the
    #: two are separate classes, and what a macro asks of either is what class it is.
    ROOT_CLASS = "TServerSocket"

    __slots__ = ("_socket", "_address", "_option", "_windowsize", "_used")

    def __init__(
        self,
        port: Any = -1,
        reuse: Any = False,
        backlog: Any = None,
        windowsize: Any = -1,
        option: Any = None,
    ) -> None:
        self._socket: Any = None
        self._option = ESocketBindOption.kInaddrAny if option is None else int(option)
        self._windowsize = int(windowsize)
        self._used = time.time()
        self._address = TInetAddress("")
        backlog = self.kDefaultBacklog if backlog is None else int(backlog)
        if isinstance(port, (str, TString)):
            self._bind_path(str(port), backlog, windowsize)
        elif int(port) >= 0:  # a negative one is ROOT's own server socket that binds nothing
            self._bind_port(int(port), bool(reuse), backlog)

    def _bind_port(self, wanted: int, reuse: bool, backlog: int) -> None:
        """Hold a TCP port open, of every interface or of the loopback alone."""
        loopback = self._option == ESocketBindOption.kInaddrLoopback
        made = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        if reuse:
            made.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
        if not self._bound(made, ("127.0.0.1" if loopback else "0.0.0.0", wanted), backlog,
                           "UnixTcpService"):  # fmt: skip
            return
        bound, taken = made.getsockname()[:2]
        name = LOOPBACK_NAME if loopback else _hostname()
        self._address = TInetAddress(bound, taken, name, valid=True)

    def _bind_path(self, path: str, backlog: int, windowsize: Any) -> None:
        """``TServerSocket(const char *path)``: a local socket, which has no address of its own.

        ROOT binds ``AF_UNIX`` for the name and answers the empty address for it - port ``-1``,
        host ``0.0.0.0``, name ``UnknownHost``, and a window size of 0 unless one was asked for -
        which is what the oracle gives for ``TServerSocket("/tmp/x")``. Its peer connects to the
        path, and the path stays on disk until someone unlinks it, as ROOT's does.
        """
        if "/" not in path:
            raise UnsupportedFeatureError(
                f"TServerSocket({path!r}) is neither a port number nor a path to bind: "
                "xrdroot binds a TCP port from a number and a local socket from a path that has "
                'a / in it, so pass one of those - as TServerSocket(0) or TServerSocket("/tmp/x").'
            )
        made = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
        if not self._bound(made, path, backlog, "UnixUnixService"):
            return
        self._address = TInetAddress(EMPTY_ADDRESS, LOCAL_PORT, UNKNOWN_HOST, valid=True)
        self._windowsize = 0 if windowsize is None or int(windowsize) < 0 else int(windowsize)

    def _bound(self, made: Any, where: Any, backlog: int, service: str) -> bool:
        """Bind ``made`` and listen there; or say why not, as ROOT does, and bind nothing."""
        try:
            made.bind(where)
            made.listen(backlog)
        except OSError as refused:
            made.close()
            self._address = TInetAddress(EMPTY_ADDRESS, LOCAL_PORT, UNKNOWN_HOST)
            report("SysError", f"TUnixSystem::{service}", "bind %s", str(refused.strerror))
            return False
        self._socket = made
        return True

    def Accept(self, opt: Any = 0, timeout: Any = None) -> Any:
        """``Accept``: the next connection, as a ``TSocket`` - ROOT's blocking wait.

        ``timeout`` is not ROOT's: ROOT waits until someone connects and says so by
        never returning, so ``None`` - the default - is that wait without an end, and
        the seconds given bound it for a caller that would rather not wait for ever.

        A connection whose caller has already gone - closed before this end ever
        accepted it, with nothing left to read - is dropped and the wait goes on for
        one that can still be talked over. ROOT hands the dead socket to its caller to
        discover for itself; here the wait is for a client, so a wait for a client it
        stays. What such a caller did send before it went is still queued, so a client
        that spoke and left is one of these, not one to skip.
        """
        del opt  # ROOT's accept options, which this kit has no authentication to use
        if self._socket is None:
            return None
        if timeout is not None:
            self._socket.settimeout(float(timeout))
        try:
            connected = self._next_connection()
        except OSError:  # a wait that ran out, or a listener given up while waiting
            return None
        finally:
            if timeout is not None and self._socket is not None:
                self._socket.settimeout(None)
        self._used = time.time()
        return TSocket._adopt(connected)

    def _next_connection(self) -> Any:
        """The next connection that still has a caller, waiting for one if it has to.

        A listener closed while this waits makes ``accept`` raise, which ``Accept``
        answers as it answers a wait that ran out - with no socket at all.
        """
        listener = self._socket
        while True:
            connected = listener.accept()[0]
            if _still_there(connected):
                return connected
            connected.close()

    def GetLocalInetAddress(self) -> TInetAddress:
        """The address this socket is bound to - the empty one where it binds nothing."""
        return self._address

    def GetLocalPort(self) -> int:
        return self._address.GetPort()

    def IsValid(self) -> bool:
        return self._socket is not None

    def ClassName(self) -> str:
        return self.ROOT_CLASS

    def IsA(self) -> Any:
        """``IsA``: the ``TClass`` of this listener - ``TServerSocket``, as ROOT names it."""
        from .reflection import TClass

        return TClass(self.ROOT_CLASS, type(self))

    @classmethod
    def Class(cls) -> Any:
        """``TServerSocket::Class()``: the class a monitor's ``IsA()`` is compared with."""
        from .reflection import TClass

        return TClass(cls.ROOT_CLASS, cls)

    def GetOption(self) -> int:
        return self._option

    def GetTcpWindowSize(self) -> int:
        """The window size it was asked for - which the standard library leaves to the system."""
        return self._windowsize

    def Touch(self) -> None:
        """Note that the socket was used just now, which ``TMonitor.GetActive`` measures."""
        self._used = time.time()

    def _selectable(self) -> Any:
        """The object ``select`` waits on: a listener is ready once a caller is waiting."""
        return self._socket

    def Close(self) -> None:
        """``Close``: the port given up. A second call leaves it as it was, as ROOT's does."""
        if self._socket is not None:
            self._socket.close()
            self._socket = None
            self._address = TInetAddress("")

    def _destruct(self) -> None:
        """``~TServerSocket``, which C++ runs as the socket's scope ends."""
        self.Close()


class TMonitor:
    """``TMonitor``: which of a group of sockets has something waiting for it.

    ``Add`` a socket - or a server socket, which is ready once a caller is waiting
    to be accepted - and ``Select`` says which one it was. ``Select(20)`` waits at
    most twenty milliseconds and answers ``kNoSocket``, which compares equal to
    ROOT's ``(TSocket *)-1``, when the wait ran out.

    ROOT does its waiting inside the main event loop. There is no event loop here,
    so the wait is the standard library's ``select``, over the sockets as they are:
    nothing is read from a socket during the wait, so no message is taken off one
    socket and left waiting for the caller to be told about another.
    """

    __slots__ = ("_active", "_inactive", "_interrupted", "_mainloop")

    def __init__(self, mainloop: Any = True) -> None:
        self._mainloop = bool(mainloop)
        #: Each socket watched and what for, in the order they were added.
        self._active: list[tuple[Any, int]] = []
        #: The ones taken out of the watch for now, which ``Activate`` puts back.
        self._inactive: list[tuple[Any, int]] = []
        self._interrupted = False

    def __repr__(self) -> str:
        return f"<TMonitor of {len(self._active)} sockets>"

    # -- the watch list ------------------------------------------------------

    def Add(self, sock: Any, interest: Any = TSocket.kRead) -> None:
        """Watch ``sock``, for reading unless another interest is named."""
        self._active.append((sock, int(interest)))

    def Remove(self, sock: Any) -> None:
        """Stop watching ``sock``, wherever it is in the watch."""
        self._active = [pair for pair in self._active if pair[0] is not sock]
        self._inactive = [pair for pair in self._inactive if pair[0] is not sock]

    def RemoveAll(self) -> None:
        """Watch nothing at all."""
        self._active.clear()
        self._inactive.clear()

    def SetInterest(self, sock: Any, interest: Any) -> None:
        """Say what ``sock`` is watched for, adding it to the watch if it was not there."""
        wanted = int(interest) or TSocket.kRead
        for pairs in (self._active, self._inactive):
            for at, (watched, _was) in enumerate(pairs):
                if watched is sock:
                    pairs[at] = (watched, wanted)
                    return
        self.Add(sock, wanted)

    def GetInterest(self, sock: Any) -> int:
        """What ``sock`` is watched for, or ``0`` when it is not watched at all."""
        for watched, interest in [*self._active, *self._inactive]:
            if watched is sock:
                return interest
        return 0

    def Activate(self, sock: Any) -> None:
        """Watch ``sock`` again, having been taken out of the watch."""
        for pair in list(self._inactive):
            if pair[0] is sock:
                self._inactive.remove(pair)
                self._active.append(pair)

    def ActivateAll(self) -> None:
        """Watch everything that was taken out of the watch again."""
        self._active.extend(self._inactive)
        self._inactive.clear()

    def DeActivateAll(self) -> None:
        """Take every socket out of the watch, keeping them on the list to come back by."""
        self._inactive.extend(self._active)
        self._active.clear()

    def IsActive(self, sock: Any) -> bool:
        return any(watched is sock for watched, _interest in self._active)

    def GetActive(self, timeout: Any = -1) -> int:
        """How many sockets are watched - and, given a millisecond timeout, how many still are.

        A socket taken out of the watch is one whose last use was longer ago than the
        timeout, which is how a loop written round ``GetActive`` ends when the other
        ends stop sending. A timeout of ``0`` resets every socket's clock instead.
        """
        if timeout is not None and int(timeout) > 0:
            self._retire(0.001 * int(timeout))
        elif timeout is not None and int(timeout) == 0:
            for watched, _interest in self._active:
                watched.Touch()
        return len(self._active)

    def _retire(self, seconds: float) -> None:
        """Take out of the watch every socket idle for longer than ``seconds``."""
        now = time.time()
        for pair in list(self._active):
            if now - getattr(pair[0], "_used", now) > seconds:
                self._active.remove(pair)
                self._inactive.append(pair)

    def GetListOfActives(self) -> list[Any]:
        """The sockets being watched, in the order they were added."""
        return [watched for watched, _interest in self._active]

    def GetListOfDeActives(self) -> list[Any]:
        return [watched for watched, _interest in self._inactive]

    # -- the wait ------------------------------------------------------------

    def Interrupt(self) -> None:
        """Ask the next ``Select`` to come back at once, as a Ctrl-C handler asks ROOT's."""
        self._interrupted = True

    def ResetInterrupt(self) -> None:
        self._interrupted = False

    def Select(self, timeout: Any = -1) -> Any:
        """The socket that is ready, ``kNoSocket`` if the wait ran out, ``0`` if interrupted.

        ``timeout`` is in milliseconds and negative for no end to the wait, which is
        ROOT's own convention: its ``Select()`` with no argument waits for ever. A wait
        with nothing to watch is still a wait - ROOT's ``select`` over no descriptor
        sleeps for the timeout it was given and only then gives up - so a monitor whose
        sockets have all been taken out answers when the timeout runs out, not before.
        """
        if self._interrupted:
            self._interrupted = False
            return 0
        seconds = _seconds(timeout)
        watching = [(sock, interest) for sock, interest in self._active if sock._selectable()]
        if not watching:
            _select.select([], [], [], seconds)
            return kNoSocket
        readable, writable = _waited(watching, seconds)
        for sock, interest in watching:
            if _is_ready(sock, interest, readable, writable):
                sock.Touch()
                return sock
        return kNoSocket


def _seconds(timeout: Any) -> float | None:
    """ROOT's timeout, in milliseconds, as the seconds a wait takes - ``None`` for no end."""
    if timeout is None or int(timeout) < 0:
        return None
    return 0.001 * int(timeout)


def _waited(watching: list[tuple[Any, int]], seconds: float | None) -> tuple[list[Any], list[Any]]:
    """Which of the watched sockets a wait of ``seconds`` found ready to read, and to write."""
    ready = _select.select(
        [sock._selectable() for sock, interest in watching if interest & TSocket.kRead],
        [sock._selectable() for sock, interest in watching if interest & TSocket.kWrite],
        [],
        seconds,
    )
    return list(ready[0]), list(ready[1])


def _is_ready(sock: Any, interest: int, readable: list[Any], writable: list[Any]) -> bool:
    """Whether one watched socket is one of the ones a wait said were ready."""
    handle = sock._selectable()
    reading = bool(interest & TSocket.kRead) and handle in readable
    writing = bool(interest & TSocket.kWrite) and handle in writable
    return reading or writing


def _host_name(host: Any) -> str:
    """The host a connection is to be made to: its name, or the number of a ``TInetAddress``."""
    return host.GetHostAddress() if isinstance(host, TInetAddress) else str(host)


def _port_number(port: Any) -> int:
    """The port's number - which a service's name has in the system's table, and ``-1`` for a
    name that is not in it, said in ROOT's words."""
    if not isinstance(port, (str, TString)):
        return int(port)
    try:
        return _socket.getservbyname(str(port), "tcp")
    except OSError:
        system = "TMacOSXSystem" if sys.platform == "darwin" else "TUnixSystem"
        report("Error", f"{system}::GetServiceByName",
               'no service "%s" with protocol "%s"\n', str(port), "tcp")  # fmt: skip
        return -1


def _hostname() -> str:
    """This machine's name, as an address bound to every interface is known by."""
    return str(_socket.gethostname())
