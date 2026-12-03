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

from typing import Any

from ...errors import ROOTError
from .fields import field_type
from .model import REntry, RField, RNTupleModel
from .reading import RNTupleDescriptor, _load
from .writing import _snapshot

__all__ = [
    "RNTupleAttrPendingRange",
    "RNTupleAttrRange",
    "RNTupleAttrSetDescriptor",
    "RNTupleAttrSetReader",
    "RNTupleAttrSetWriter",
]

#: The record an attribute set keeps the user's values in, after the range's start and length.
USER_DATA = "_userData"


class RNTupleAttrError(ROOTError):
    """``ROOT::RException`` as an attribute set throws it: a range used once it is gone."""


class RNTupleAttrPendingRange:
    """``RNTupleAttrPendingRange``: a range begun and not yet committed - where it starts.

    Committing one uses it up, as moving it into ``CommitRange`` does in C++, and
    it is false from then on.
    """

    def __init__(self, start: int) -> None:
        self._start, self._valid = start, True

    def GetStart(self) -> int:
        if not self._valid:
            raise RNTupleAttrError("Tried to get the start of an invalid AttrPendingRange.")
        return self._start

    def IsValid(self) -> bool:
        return self._valid

    __bool__ = IsValid

    def __repr__(self) -> str:
        state = f"from entry {self._start}" if self._valid else "committed"
        return f"<RNTupleAttrPendingRange {state}>"


class RNTupleAttrSetWriter:
    """``RNTupleAttrSetWriter``: an attribute set being written alongside its RNTuple."""

    def __init__(self, main: Any, model: RNTupleModel, name: str) -> None:
        self._main = main
        self._model = model._handed_over()
        self._model.Freeze()
        specs = {field: made.kind().spec for field, made in self._model.fields().items()}
        ntuple = main._sink.ntuple
        self._ntuple = ntuple.attribute_set(name, specs, self._model.GetDescription())
        self._closed = False

    def _require_open(self) -> None:
        if self._closed:
            raise RNTupleAttrError(f"the attribute set {self._ntuple.name!r} was closed, so it "
                                   f"takes no more ranges")  # fmt: skip

    def GetModel(self) -> RNTupleModel:
        return self._model

    def CreateEntry(self) -> REntry:
        return self._model.CreateEntry()

    def BeginRange(self) -> RNTupleAttrPendingRange:
        """``BeginRange()``: a range starting at the next entry the RNTuple is filled with."""
        self._require_open()
        return RNTupleAttrPendingRange(self._main.GetNEntries())

    def CommitRange(self, pending: RNTupleAttrPendingRange, entry: REntry | None = None) -> None:
        """``CommitRange(range)``: the range ended at the entries filled so far, and stored
        with the values of the model's entry - or of ``entry``."""
        self._require_open()
        if not pending:
            raise RNTupleAttrError("Tried to commit an invalid or already committed attribute "
                                   "range: BeginRange() starts a new one.")  # fmt: skip
        start = pending.GetStart()
        values = (self._model.GetDefaultEntry() if entry is None else entry).values()
        user = {name: _snapshot(held) for name, held in values.items()}
        self._ntuple.fill(_rangeStart=start, _rangeLen=self._main.GetNEntries() - start,
                          _userData=user)  # fmt: skip
        pending._valid = False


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
        for name, held in target.values().items():
            _load(held, self._column(name)[number])
        return found[0]

    def GetAttributes(self, entry: Any = None) -> list[int]:
        """``GetAttributes()``: every attribute entry, in the order the ranges start - or,
        given an entry of the main RNTuple, those whose range holds it."""
        if entry is None:
            return [number for _range, number in self._ranges]
        return self.GetAttributesContainingRange(entry, int(entry) + 1)

    def GetAttributesContainingRange(self, start: Any, end: Any) -> list[int]:
        """The attribute entries whose range holds all of ``[start, end)``."""
        if int(end) <= int(start):
            return []
        return [at for held, at in self._ranges if held._holds(int(start), int(end))]

    def GetAttributesInRange(self, start: Any, end: Any) -> list[int]:
        """The attribute entries whose range is all inside ``[start, end)``."""
        if int(end) <= int(start):
            return []
        return [at for held, at in self._ranges if held._within(int(start), int(end))]
