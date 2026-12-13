"""A tree's entries as the bytes its baskets hold them as: what a copy takes over unread.

ROOT reads each entry into objects and streams them again. What comes out is
what went in, but for a few words, and those are changed here where they are:

* An entry that holds whole objects may point back at places in itself - a
  class it named before, an object it met - and ROOT counts those from the
  start of the basket's key. The copy's basket puts the entry somewhere else,
  so each is counted from the start of the entry instead, as
  :class:`~xrdroot.writer.Placed` has them.
* A reference, and an object one may point at, name the process that numbered
  them by the index of a ``ProcessID`` record of the file, which the copy's
  file gives an index of its own.
* ROOT's reader puts the process that numbered an object, as the session
  counts processes, in the top byte of the object's identifier, and the copy
  of a split object's identifiers has it there.
* A histogram read is in no directory, so ``TH1::Streamer`` clears the bit
  that says it is in one; and a ``TRef`` read into a member whose comment names
  an action is given the bits that number the action.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from ...errors import FormatError
from ...interp import (
    HISTOGRAM,
    REFERENCED,
    Arrays,
    HeapFlat,
    HeapRows,
    Values,
    element_named,
    remark,
)
from ...merging.relocate import Noting
from ...writer import MUST_CLEANUP, Stored

__all__ = ["source_process", "stored"]

#: The bits of an identifier that number the object, and the most its top byte holds.
NUMBER_MASK, FAR = 0xFFFFFF, 0xFF
#: ``TRef``'s bits number its action from the seventeenth on.
ACTION_SHIFT = 16
#: How far into a ``TObject`` its bits are: past its version and its identifier.
BITS_AT = 6


def stored(branch: Any, rows: Iterable[Any], source: Any, marks: Any = None) -> list[Stored]:
    """These entries of ``branch``, each as its basket holds it, for the file being written:
    ``source`` is the one they are read from, if they are read from a file. ``marks`` is the
    branch of the bits of the objects whose identifiers these are, if that is what they are."""
    processes, action = _Renumbered(source), _commented(branch)
    found = [_entry(branch, *at, processes, action) for at in _places(branch, rows)]
    if marks is None:
        return found
    return [
        _identified(entry, basket.data[basket.start_of(at, 0) : _end(basket, at)], source)
        for entry, (basket, at) in zip(found, _places(marks, rows), strict=True)
    ]


def _places(branch: Any, rows: Iterable[Any]) -> Iterator[tuple[Any, int]]:
    """Each entry's basket, and which of the basket's entries it is."""
    for row in rows:
        for index, low, _high in branch._spans(int(row), int(row) + 1):
            yield branch.basket(index), low


def _identified(entry: Stored, bits: bytes, source: Any) -> Stored:
    """An entry of identifiers with the process that numbered each object a reference may point
    at in the top byte of the object's own, given the bits of the same objects."""
    numbers = bytearray(entry)
    for at, process in enumerate(_numbered_by(bits)):
        pid = None if process is None else source_process(source, process)
        if pid is not None:
            (number,) = struct.unpack_from(">I", numbers, at * 4)
            top = min(pid.GetUniqueID(), FAR) << 24
            struct.pack_into(">I", numbers, at * 4, number & NUMBER_MASK | top)
    return Stored(numbers)


def _numbered_by(bits: bytes | bytearray) -> Iterator[int | None]:
    """The index of the process that numbered each object whose bits these are: after its own
    bits, where a reference may point at it."""
    at = 0
    while at < len(bits):
        (word,) = struct.unpack_from(">I", bits, at)
        marked = bool(word & REFERENCED)
        yield struct.unpack_from(">H", bits, at + 4)[0] if marked else None
        at += 6 if marked else 4


def source_process(source: Any, index: int) -> Any:
    """The session's process that the ``ProcessID{index}`` record of the file a clone copies
    from names, or ``None`` when nothing here knows the file, or it recorded no process at that
    index."""
    from ..core.references import TProcessID

    if source is None:
        return None
    name = f"ProcessID{int(index)}"
    try:
        members = source[name]
    except KeyError:  # a reference one file wrote to another's numbering that is not here
        return None
    named = members.get("TNamed", members)
    return TProcessID._adopt(name, str(named.get("fTitle", "")))


class _Renumbered(dict[int, int]):
    """The index the file being written gives the process of each of the source's records: the
    index it had, when nothing is being written or nothing says what process that was."""

    def __init__(self, source: Any) -> None:
        super().__init__()
        self._source = source

    def __missing__(self, index: int) -> int:
        from ..core.directories import current_file

        file, process = current_file(), source_process(self._source, index)
        given = -1 if file is None or process is None else int(file.WriteProcessID(process))
        self[index] = index if given < 0 else given
        return self[index]


class _Met(Noting):
    """An entry read for where in it are the words a copy of it changes."""

    __slots__ = ("bits", "processes", "changes")

    def __init__(self, data: bytes, offset: int) -> None:
        super().__init__(data, offset)
        #: Where each ``TObject``'s bits are, and each index of a process.
        self.bits: list[int] = []
        self.processes: list[int] = []
        #: Where bits are that reading the object changes, and what it makes of them.
        self.changes: list[tuple[int, Callable[[int], int]]] = []

    def referenced(self) -> tuple[int, int, int | None]:
        self.bits.append(self.pos + BITS_AT)
        return super().referenced()

    def process(self) -> int:
        self.processes.append(self.pos)
        return super().process()

    def noted(self, what: str, read: Callable[[Any], Any]) -> Any:
        first = len(self.bits)
        value = read(self)
        self.changes.append((self.bits[first], _changed(what)))
        return value


def _changed(what: str) -> Callable[[int], int]:
    """What reading does to the bits of a histogram, or of a reference with an action."""
    from ..core.references import TRef

    if what == HISTOGRAM:
        return lambda bits: bits & ~MUST_CLEANUP
    action = TRef.AddExec(what.partition(":")[2]) << ACTION_SHIFT
    return lambda bits: bits | action


def _entry(branch: Any, basket: Any, at: int, processes: _Renumbered,
           action: str | None) -> Stored:  # fmt: skip
    start, end = basket.start_of(at, 0), _end(basket, at)
    raw = bytearray(basket.data[start:end])
    if isinstance(branch.column, (HeapFlat, HeapRows)):
        _renumber(raw, _numbering(raw), processes)
    if not isinstance(branch.column, Values) or isinstance(branch.column, Arrays):
        return Stored(raw)  # numbers: nothing in them points anywhere
    begins = start + basket.keylen
    reader = _Met(basket.data, basket.keylen)
    try:
        branch._object(branch.column, reader, basket, at, begins + branch.leaf.offset)
    except FormatError:  # not what the file describes: taken as it stands, as "fast" takes all
        return Stored(raw)
    if action is not None:
        reader.changes.append((reader.bits[0], _changed(action)))
    return _altered(raw, reader, begins, processes)


def _altered(raw: bytearray, reader: _Met, begins: int, processes: _Renumbered) -> Stored:
    """An entry, which ``begins`` there as ``reader`` counted, with the words met changed."""
    places = [place - begins for place in reader.places]
    for place in places:
        _alter(">I", raw, place, lambda word: word - begins)
    for place, change in reader.changes:
        _alter(">I", raw, place - begins, change)
    _renumber(raw, [place - begins for place in reader.processes], processes)
    return Stored(raw, places)


def _commented(branch: Any) -> str | None:
    """The action the comment of a branch's member names, for a branch of one ``TRef``."""
    record = getattr(branch, "record", None)
    if record is None:
        return None
    described = branch._source.streamers().get(record.classname, {})
    member = described.get(element_named(record, branch._source))
    return None if member is None else remark(member.typename, member.title)


def _numbering(raw: bytearray) -> list[int]:
    """Where in a split ``fBits`` the indices of processes are."""
    found, at = [], 0
    for process in _numbered_by(raw):
        at += 4
        if process is not None:
            found.append(at)
            at += 2
    return found


def _renumber(raw: bytearray, places: list[int], processes: _Renumbered) -> None:
    for place in places:
        _alter(">H", raw, place, processes.__getitem__)


def _alter(form: str, raw: bytearray, place: int, change: Callable[[int], int]) -> None:
    """Change one number of an entry, where it stands."""
    (word,) = struct.unpack_from(form, raw, place)
    struct.pack_into(form, raw, place, change(word))


def _end(basket: Any, at: int) -> int:
    """Where an entry ends: where the table says, or - every entry as long - the next begins."""
    if len(basket.offsets):
        return int(basket.end_of(at))
    return int(basket.start_of(at + 1, 0))
