"""RNTuple attributes: values that hold for ranges of an RNTuple's entries.

An attribute set is made from a writer, ``CreateAttributeSet(model, name)``,
with a model of its own. ``BeginRange()`` marks where a range starts - the
entries the writer has filled so far - and ``CommitRange(range)`` ends it
there, storing the attribute model's values with the range: an entry of the
attribute set, which is an RNTuple of its own that the main one's footer
links (see :meth:`xrdroot.rntuple.WritableRNTuple.attribute_set`). Reading,
``OpenAttributeSet(name)`` gives a reader of the set: ``GetAttributes(i)``
numbers the attribute entries whose range holds entry ``i``, and
``LoadEntry(n)`` puts entry ``n``'s values in the model's entry and hands
back its range.
"""

from __future__ import annotations

import sys
from typing import Any

from .descriptor import ENTupleStructure, _Range
from .fields import field_type
from .model import REntry, RException, RField, RNTupleModel
from .reading import RNTupleDescriptor, _load
from .writing import _snapshot

__all__ = [
    "RNTupleAttrEntryIterable",
    "RNTupleAttrPendingRange",
    "RNTupleAttrRange",
    "RNTupleAttrSetDescriptor",
    "RNTupleAttrSetReader",
    "RNTupleAttrSetWriter",
    "announce",
]

#: The record an attribute set keeps the user's values in, after the range's start and length.
USER_DATA = "_userData"

#: The words ROOT's serializer prints of a footer that links attribute sets: the feature is
#: experimental, and ``SerializeFooter`` and ``DeserializeFooter`` both say so.
EXPERIMENTAL = (
    "Warning in <ROOT.NTuple>: RNTuple Attributes are experimental. They are not guaranteed "
    "to be readable back in the future (but your main data is)"
)

#: The words a pending range's destructor prints when it is dropped without being committed.
UNCOMMITTED = (
    "Warning in <ROOT.NTuple>: A pending attribute range was not committed! If CommitRange() "
    "is not explicitly called before closing the main Writer, the attributes will not be "
    "saved to storage!"
)


def announce(count: int) -> None:
    """``SerializeFooter``'s warning of a footer that links ``count`` attribute sets.

    ROOT prints it when it writes such a footer and again when it reads one, so a test that
    does both expects the line twice over - which a diagnostic check takes, since it reads
    the message and not how often it came.
    """
    if count:
        sys.stderr.write(EXPERIMENTAL + "\n")


class RNTupleAttrError(RException):
    """``ROOT::RException`` as an attribute set throws it: a range used once it is gone."""


class RNTupleAttrPendingRange:
    """``RNTupleAttrPendingRange``: a range begun and not yet committed - where it starts.

    Committing one uses it up, as moving it into ``CommitRange`` does in C++, and
    it is false from then on.
    """

    def __init__(self, start: Any = None, owner: Any = None) -> None:
        #: ``fStart``, ``fModelId``'s set and ``fWasCommitted``: a range made of nothing -
        #: ``RNTupleAttrPendingRange range;`` - is one no set made, and so is invalid.
        self._start = 0 if start is None else int(start)
        self._owner = owner if start is not None else None
        self._was_committed = False
        self._warned = False

    def _taken(self) -> None:
        """What C++'s move does to the range it leaves behind: ``fWasCommitted`` set, and
        the range's own set swapped away, so that it reads as one no set made."""
        self._was_committed, self._owner = True, None

    def __del__(self) -> None:
        """``~RNTupleAttrPendingRange``: a range dropped uncommitted warns, as ROOT's does."""
        if not getattr(self, "_was_committed", True):
            self._abandoned()

    def _abandoned(self) -> None:
        """The warning of a range never committed, printed once: ROOT's destructor says it,
        and so does the writer when it closes on a range no ``CommitRange`` will get."""
        if not self._was_committed and not self._warned:
            self._warned = True
            sys.stderr.write(UNCOMMITTED + "\n")

    def GetStart(self) -> int:
        if not self.IsValid():
            raise RNTupleAttrError("Tried to get the start of an invalid AttrPendingRange.")
        return self._start

    def IsValid(self) -> bool:
        """``IsValid()``: whether a set made this range - which one it was moved out of is not."""
        return self._owner is not None

    __bool__ = IsValid

    def __repr__(self) -> str:
        state = f"from entry {self._start}" if self.IsValid() else "committed"
        return f"<RNTupleAttrPendingRange {state}>"


class RNTupleAttrSetWriter:
    """``RNTupleAttrSetWriter``: an attribute set being written alongside its RNTuple."""

    def __init__(self, main: Any, model: RNTupleModel, name: str, options: Any = None) -> None:
        self._main = main
        #: ``ValidateAttributeModel``: an attribute model holds values and nothing else, so a
        #: projection of another field - or a streamer's opaque bytes - is refused by ROOT.
        if model.projected():
            raise RNTupleAttrError("The Model used to create an AttributeSet cannot contain "
                                   "projected fields.")  # fmt: skip
        for field, made in model.fields().items():
            if made.GetStructure() == ENTupleStructure.kStreamer:
                raise RNTupleAttrError("The Model used to create an AttributeSet cannot contain "
                                       f"Streamer field '{field}'")  # fmt: skip
        self._model = model._handed_over()
        self._model.Freeze()
        specs = {field: made.kind().spec for field, made in self._model.fields().items()}
        ntuple = main._sink.ntuple
        #: ROOT clones the main sink with the set's own write options, so that a set may be
        #: compressed unlike the RNTuple it holds values for; the set here is written by the
        #: same sink, so ``options`` says nothing yet of how its pages are sealed.
        self._options = options
        self._ntuple = ntuple.attribute_set(name, specs, self._model.GetDescription())
        self._closed = False
        #: The ranges begun and not committed: a writer closing with one of these never stores
        #: the values it was given, and ROOT warns of it when the range is dropped.
        self._pending: list[RNTupleAttrPendingRange] = []

    def _require_open(self) -> None:
        """ROOT's handle to a closed set: the writer's ``CloseImpl`` took it, or the writer
        - and the file - is gone, after which the set can be given no more ranges."""
        if self._closed or self._main._sink.closed:
            raise RNTupleAttrError(f"the attribute set {self._ntuple.name!r} was closed, so it "
                                   f"takes no more ranges")  # fmt: skip

    def GetModel(self) -> RNTupleModel:
        return self._model

    def CreateEntry(self) -> REntry:
        return self._model.CreateEntry()

    def _spent(self, pending: RNTupleAttrPendingRange) -> None:
        """A range this set has been given back: committed, or refused, either way finished."""
        if pending in self._pending:
            self._pending.remove(pending)

    def _warn_pending(self) -> None:
        """The writer is closing: every range still begun will never be committed, so what it
        was given is lost, and ROOT's destructor warning says so for each of them."""
        for pending in self._pending:
            pending._abandoned()
        self._pending.clear()

    def BeginRange(self) -> RNTupleAttrPendingRange:
        """``BeginRange()``: a range starting at the next entry the RNTuple is filled with."""
        self._require_open()
        made = RNTupleAttrPendingRange(self._main.GetNEntries(), self)
        self._pending.append(made)
        return made

    def CommitRange(self, pending: RNTupleAttrPendingRange, entry: REntry | None = None) -> None:
        """``CommitRange(range)``: the range ended at the entries filled so far, and stored
        with the values of the model's entry - or of ``entry``.

        The range is spent before anything is checked, as ROOT spends it: a caller that has
        passed it here has given it up, so a range this set never took - one of another set,
        or one already committed - is refused without it warning that it was never committed.
        """
        self._require_open()
        pending._was_committed = True
        self._spent(pending)
        if pending._owner is not self:
            pending._owner = None
            raise RNTupleAttrError(f"Range passed to CommitRange() of AttributeSet "
                                   f"'{self._ntuple.name}' was not created by it or was "
                                   f"already committed.")  # fmt: skip
        if entry is not None:
            self._model._check_entry(entry)
        start = pending._start
        pending._owner = None
        values = (self._model.GetDefaultEntry() if entry is None else entry).values()
        user = {name: _snapshot(held) for name, held in values.items()}
        self._ntuple.fill(_rangeStart=start, _rangeLen=self._main.GetNEntries() - start,
                          _userData=user)  # fmt: skip


class RNTupleAttrRange:
    """``RNTupleAttrRange``: the entries of the main RNTuple an attribute entry holds for."""

    def __init__(self, start: int = 0, length: int = 0) -> None:
        self._start, self._length = int(start), int(length)

    @staticmethod
    def FromStartLength(start: Any, length: Any) -> RNTupleAttrRange:
        return RNTupleAttrRange(start, length)

    @staticmethod
    def FromStartEnd(start: Any, end: Any) -> RNTupleAttrRange:
        """``FromStartEnd(start, end)``: ``end`` one past the last entry of the range."""
        if int(end) < int(start):
            raise RNTupleAttrError(f"an attribute range cannot end at {end}, before its start "
                                   f"{start}")  # fmt: skip
        return RNTupleAttrRange(start, int(end) - int(start))

    def GetStart(self) -> int:
        return self._start

    def GetEnd(self) -> int:
        return self._start + self._length

    def GetLength(self) -> int:
        return self._length

    def GetFirst(self) -> int | None:
        """The first entry of the range, or nothing - ``std::nullopt`` - for an empty one."""
        return self._start if self._length else None

    def GetLast(self) -> int | None:
        """The last entry of the range, or nothing for an empty one."""
        return self._start + self._length - 1 if self._length else None

    def GetFirstLast(self) -> tuple[int, int] | None:
        first, last = self.GetFirst(), self.GetLast()
        return None if first is None or last is None else (first, last)

    def GetStartLength(self) -> tuple[int, int]:
        return self._start, self._length

    def _holds(self, start: int, end: int) -> bool:
        """Whether every entry of ``[start, end)`` is in this range."""
        return self._start <= start and end <= self.GetEnd()

    def _within(self, start: int, end: int) -> bool:
        """Whether every entry of this range is in ``[start, end)``."""
        return start <= self._start and self.GetEnd() <= end

    def __repr__(self) -> str:
        return f"<RNTupleAttrRange [{self._start}, {self.GetEnd()})>"


class RNTupleAttrSetDescriptor:
    """``RNTupleAttrSetDescriptor``: an attribute set as the RNTuple's footer links it."""

    def __init__(self, linked: Any) -> None:
        self._linked = linked

    def GetName(self) -> str:
        return str(self._linked.name)

    def GetSchemaVersionMajor(self) -> int:
        return int(self._linked.version[0])

    def GetSchemaVersionMinor(self) -> int:
        return int(self._linked.version[1])

    def GetAnchorLength(self) -> int:
        """How long the anchor of the set's own RNTuple is, unpacked."""
        return int(self._linked.anchor.length)


def _user_model(ntuple: Any) -> RNTupleModel:
    """The model of an attribute set's own fields: the members of its ``_userData``."""
    model = RNTupleModel()
    for name, cxx in _user_fields(ntuple).items():
        model.AddField(RField(name, field_type(cxx)))
    return model


def _user_fields(ntuple: Any) -> dict[str, str]:
    """Each field of the user's model, by name, and the C++ type the file gives it."""
    fields = ntuple._store.schema.fields
    record = next(field for field in fields if field.top and field.name == USER_DATA)
    return {fields[child].name: fields[child].type for child in record.children}


class RNTupleAttrEntryIterable(_Range):
    """``RNTupleAttrEntryIterable``: the attribute entries a range of the RNTuple asks for.

    ``begin()`` and ``end()`` are ROOT's - a program compares them to ask whether any entry
    answers - and a range-for walks the numbers themselves.
    """

    def __repr__(self) -> str:
        return f"<range of {len(self._items)} attribute entries>"


class RNTupleAttrSetReader:
    """``RNTupleAttrSetReader``: an attribute set read back - its entries, by range."""

    def __init__(self, ntuple: Any, reader: Any = None) -> None:
        #: The reader the set was opened from, which owns the file its pages are read from,
        #: so that the set may outlive it, as ROOT's may.
        self._ntuple, self._reader = ntuple, reader
        self._model = _user_model(ntuple)
        self._model.Freeze()
        starts = ntuple["_rangeStart"].array()
        lengths = ntuple["_rangeLen"].array()
        pairs = enumerate(zip(starts, lengths, strict=True))
        found = [(RNTupleAttrRange(start, length), index) for index, (start, length) in pairs]
        #: Every attribute entry's range and number, in the order the ranges start.
        self._ranges = sorted(found, key=lambda pair: pair[0].GetStart())
        self._columns: dict[str, Any] = {}

    def GetModel(self) -> RNTupleModel:
        return self._model

    def CreateEntry(self) -> REntry:
        return self._model.CreateEntry()

    def GetDescriptor(self) -> RNTupleDescriptor:
        """The descriptor of the set's own RNTuple: its name, and its model's description."""
        return RNTupleDescriptor(self._ntuple)

    def GetNEntries(self) -> int:
        return len(self._ranges)

    def _column(self, name: str) -> Any:
        if name not in self._columns:
            self._columns[name] = self._ntuple[f"{USER_DATA}.{name}"].array()
        return self._columns[name]

    def LoadEntry(self, index: Any, entry: REntry | None = None) -> RNTupleAttrRange:
        """``LoadEntry(n)``: attribute entry ``n``'s values put in the model's entry - or in
        ``entry`` - and the range of the main RNTuple's entries they hold for."""
        number = int(index)
        found = [held for held, at in self._ranges if at == number]
        if not found:
            raise IndexError(f"this attribute set has {len(self._ranges)} entries, so there is "
                             f"no entry {number}")  # fmt: skip
        target = self._model.GetDefaultEntry() if entry is None else entry
        self._model._check_entry(target)
        for name, held in target.values().items():
            _load(held, self._column(name)[number])
        return found[0]

    def GetAttributes(self, entry: Any = None) -> Any:
        """``GetAttributes()``: every attribute entry, in the order the ranges start - or,
        given an entry of the main RNTuple, those whose range holds it."""
        if entry is None:
            return RNTupleAttrEntryIterable(number for _range, number in self._ranges)
        return self.GetAttributesContainingRange(entry, int(entry) + 1)

    def GetAttributesContainingRange(self, start: Any, end: Any) -> Any:
        """The attribute entries whose range holds all of ``[start, end)``."""
        if self._empty(start, end):
            return RNTupleAttrEntryIterable(())
        return RNTupleAttrEntryIterable(
            at for held, at in self._ranges if held._holds(int(start), int(end))
        )

    def GetAttributesInRange(self, start: Any, end: Any) -> Any:
        """The attribute entries whose range is all inside ``[start, end)``."""
        if self._empty(start, end):
            return RNTupleAttrEntryIterable(())
        return RNTupleAttrEntryIterable(
            at for held, at in self._ranges if held._within(int(start), int(end))
        )

    def _empty(self, start: Any, end: Any) -> bool:
        """Is the range asked for one no entry is in? ROOT warns of it, and finds nothing in
        it whether or not a range of no length would have been empty anyway."""
        if int(end) > int(start):
            return False
        sys.stderr.write(
            f"Warning in <ROOT.NTuple>: empty range given when getting attributes from "
            f"Attribute Set '{self.GetDescriptor().GetName()}' (range given: [{int(start)}, "
            f"{int(end)})).\n"
        )
        return True
