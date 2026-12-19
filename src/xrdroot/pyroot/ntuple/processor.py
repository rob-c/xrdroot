"""``RNTupleProcessor``: several RNTuples read as one - one after another, or side by side.

A chain, ``CreateChain(specs)``, reads RNTuples one after another, its
entries numbered on across them; a join, ``CreateJoin(primary, auxiliary,
joinFields)``, reads the primary's entries and with each the auxiliary
entry whose join fields hold the same values, its fields named
``auxiliary.field``. ``RequestField<T>(name)`` hands out the holder the
current entry's value is put in as the processor is iterated, and says -
with ``HasValue()`` - whether the entry being processed has a value for
that field at all: a chained RNTuple may not have the field, and a join
may find no entry in the auxiliary.

The RNTuples a processor reads are named by ``RNTupleOpenSpec``\\ s: a name
and either the file it is in or an open directory holding it, so a
``TMemFile`` an RNTuple was just written into is read back the same way.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ...cppstd.streams import cout
from ..core.objects import typed
from .fields import RFieldPtr, field_type
from .model import RException
from .reading import RNTupleReader, _load

__all__ = [
    "RNTupleOpenSpec",
    "RNTupleProcessor",
    "RNTupleProcessorOptionalPtr",
    "RNTupleProcessorProvenance",
]

#: ``ROOT::kInvalidNTupleIndex``: what a load that found no such entry answers.
kInvalidNTupleIndex = 2**64 - 1

#: The most join fields an RNTuple join may be told to match on: ROOT keeps a table of
#: at most this many keys' values, so a wider join is refused rather than scanned.
MAX_JOIN_FIELDS = 4

#: The width of one box ``PrintStructure`` draws, and the room its text has inside it.
BOX_WIDTH = 31
BOX_TEXT = BOX_WIDTH - 4


class RNTupleProcessorProvenance:
    """``RNTupleProcessorProvenance``: which processor a field of the entry came from.

    A processor's entry is filled by each of the processors it is made of, and
    this says which one a value is from - a chain's member, or a join's
    auxiliary, with the position it holds there. Nothing here reads it, the
    entries being loaded field by field; it exists because a program that drives
    a processor's loading itself hands one in.
    """

    def __init__(self, number: Any = 0, entries: Any = None) -> None:
        self.fNumber, self.fEntries = int(number), dict(entries or {})


class RNTupleOpenSpec:
    """``RNTupleOpenSpec``: an RNTuple's name, and the file or directory it is in."""

    def __init__(self, name: Any, storage: Any) -> None:
        self.fNTupleName = str(name)
        #: The file's path, or the open directory - a ``TFile``, a ``TMemFile`` - holding it.
        self.fStorage = storage if not isinstance(storage, bytes) else str(storage)

    def __repr__(self) -> str:
        return f"<RNTupleOpenSpec {self.fNTupleName!r} in {self.fStorage!r}>"


def _spec(given: Any) -> RNTupleOpenSpec:
    """An open spec, from one or from its braced ``{name, storage}``."""
    if isinstance(given, RNTupleOpenSpec):
        return given
    name, storage = given
    return RNTupleOpenSpec(name, storage)


def _reader(spec: RNTupleOpenSpec) -> RNTupleReader:
    """An RNTuple read from the file or the open directory its spec names."""
    return RNTupleReader.Open(spec.fNTupleName, spec.fStorage)


def _has(reader: RNTupleReader, name: str) -> bool:
    """Whether the RNTuple has that field - the reader's own names, dotted for a member."""
    if name in reader._ntuple:
        return True
    head, dot, rest = name.partition(".")
    return bool(dot) and head in reader._ntuple and f"{head}.{rest}" in reader._ntuple


class RNTupleProcessorOptionalPtr:
    """``RNTupleProcessorOptionalPtr<T>``: one field of the entry being processed.

    ``HasValue()`` says whether the entry has a value for it at all; ``*p`` - a
    Python ``deref`` - reads it, and ``BindRawPtr`` points the field at a value
    of the program's own instead of the one the processor holds.
    """

    #: What tells the macro runtime's ``deref`` that ``*p`` is this holder's value.
    _cint_cell = True

    def __init__(self, holder: Any, name: str) -> None:
        self._holder, self._name = holder, name
        #: Whether the holder holds a value of the entry being processed.
        self._valid = False
        #: A program's own pointer, which the field's values are put in instead.
        self._bound: Any = None

    def __repr__(self) -> str:
        state = "valid" if self._valid else "absent"
        return f"<RNTupleProcessorOptionalPtr {self._name!r}, {state}>"

    @property
    def value(self) -> Any:
        """``*p``: what the field's holder holds."""
        return _value_of(self._bound if self._bound is not None else self._holder)

    def HasValue(self) -> bool:
        return self._valid

    def GetPtr(self) -> Any:
        """``GetPtr()``: the holder of the current entry's value - the bound one, if any."""
        return None if not self._valid else self._bound or self._holder

    def GetRawPtr(self) -> Any:
        return self.GetPtr()

    def BindRawPtr(self, pointer: Any) -> None:
        """``BindRawPtr(&value)``: put the field's values in the program's own memory."""
        self._bound = pointer

    def _set(self, value: Any, kind: Any) -> None:
        """One entry's value of the field, and that the entry has one."""
        _load(self._bound if self._bound is not None else self._holder, value, kind)
        self._valid = True

    def _absent(self) -> None:
        """This entry has no value for the field: the last one read stays where it is."""
        self._valid = False


def _value_of(holder: Any) -> Any:
    """What a field's holder holds: a ``shared_ptr``'s value, or the container itself."""
    return holder.value if isinstance(holder, RFieldPtr) else holder


class _ProcessorEntry:
    """``RNTupleProcessorEntry``: the fields a processor has been asked for, by name."""

    def __init__(self, processor: RNTupleProcessor) -> None:
        self._processor = processor

    def GetFieldIndices(self) -> frozenset[str]:
        """The names of the requested fields, which is what the entry holds of them."""
        return frozenset(self._processor._pointers)

    def FindFieldName(self, index: Any) -> str:
        return str(index)


#: One entry of the plan a processor walks: which processor it is in, and which entry.
_Step = tuple[int, int, RNTupleReader]


class RNTupleProcessor:
    """The entries of a chain or a join, and the holders of the fields asked for."""

    def __init__(
        self,
        sources: list[tuple[str, RNTupleReader, RNTupleOpenSpec]],
        join: list[str] | None,
        name: str = "",
        join_aux: str = "",
    ) -> None:
        #: Each RNTuple read, in order, with the prefix its fields are named under.
        self._sources = sources
        #: The fields a join matches on, or ``None`` for a chain.
        self._join = join
        #: The name an auxiliary's fields are prefixed with, which is its RNTuple's.
        self._join_aux = join_aux
        self.fProcessorName = name or (sources[0][2].fNTupleName if sources else "")
        self._pointers: dict[str, RNTupleProcessorOptionalPtr] = {}
        self._plan: list[_Step] = []
        #: The auxiliary entry each primary entry matched, or ``INVALID`` for none.
        self._matched: dict[int, int] = {}
        self._initialised = False
        self._processed = 0
        self._number = 0
        self._entry = 0
        self.fEntry = _ProcessorEntry(self)

    @staticmethod
    def CreateChain(specs: Any, name: Any = "", model: Any = None) -> RNTupleProcessor:
        """``CreateChain(specs[, name])``: the RNTuples one after another, their entries
        numbered on across them. A name is given for the processor, else the first
        RNTuple's acknowledges it."""
        given = [_spec(each) for each in specs]
        if not given:
            raise RException(
                "cannot create a chain RNTupleProcessor: at least one RNTuple must be provided"
            )
        sources = [("", _reader(each), each) for each in given]
        return RNTupleProcessor(sources, None, str(name or ""))

    @staticmethod
    def CreateJoin(
        primary: Any, auxiliary: Any, fields: Any, *models: Any
    ) -> RNTupleProcessor:
        """``CreateJoin(primary, auxiliary, joinFields)``: each primary entry with the
        auxiliary entry whose join fields hold the same values - or, with no join fields,
        of the same number. The auxiliary's fields are named ``RNTuple.field``."""
        main, aux = _spec(primary), _spec(auxiliary)
        join = [str(field) for field in fields]
        _check_join_fields(join)
        sources = [("", _reader(main), main), (aux.fNTupleName, _reader(aux), aux)]
        return RNTupleProcessor(
            list(sources), join, main.fNTupleName, aux.fNTupleName
        )

    @typed
    def RequestField(self, kind: Any, name: Any, value: Any = None) -> Any:
        """``RequestField<T>(name[, &value])``: the holder each entry's value of the field is
        put in, and whether the entry being processed has one."""
        self._initialise()
        found = RNTupleProcessorOptionalPtr(field_type(kind).holder(), str(name))
        if value is not None:
            found.BindRawPtr(value)
        self._pointers[str(name)] = found
        return found

    def Connect(self, indices: Any, provenance: Any = None, update_fields: bool = False) -> None:
        """``Connect(fieldIndices, provenance[, updateFields])``: attach the entry's fields to
        the pages being read. Each field is read from the column it lives in here, so the
        connection is made once per field and there is nothing to do again."""
        self._initialise()

    # -- iteration ---------------------------------------------------------------------

    def begin(self) -> Any:
        """``begin()``: an iterator at the first entry, which that entry is loaded for."""
        return _ProcessorIterator(self, 0)

    def end(self) -> Any:
        """``end()``: the iterator one entry past the last, which loads nothing."""
        return _ProcessorIterator(self, kInvalidNTupleIndex)

    def __iter__(self) -> Iterator[int]:
        """The global number of every entry, each loaded as it is handed out."""
        self._initialise()
        self._processed = 0
        entry = self._load(0)
        while entry != kInvalidNTupleIndex:
            yield entry
            entry = self._load(entry + 1)

    def LoadEntry(self, entryNumber: Any) -> int:
        """``LoadEntry(n)``: entry ``n``'s values put in the requested fields, and ``n``
        returned - or ``kInvalidNTupleIndex`` when the processor has no entry ``n``."""
        self._initialise()
        return self._load(int(entryNumber))

    def GetNEntriesProcessed(self) -> int:
        return self._processed

    def GetCurrentEntryNumber(self) -> int:
        return self._entry

    def GetCurrentProcessorNumber(self) -> int:
        return self._number

    def GetProcessorName(self) -> str:
        return self.fProcessorName

    # -- loading -----------------------------------------------------------------------

    def _load(self, entry: int) -> int:
        """One entry of the plan, in the holders the program asked for."""
        if not 0 <= entry < len(self._plan):
            return kInvalidNTupleIndex
        number, local, reader = self._plan[entry]
        self._number, self._entry = number, entry
        self._fill(number, local, reader)
        self._processed += 1
        return entry

    def _fill(self, number: int, local: int, reader: RNTupleReader) -> None:
        """Every requested field's value for the entry: the fields of a chained or primary
        processor's own, or - under its prefix - the ones of a join's auxiliary."""
        for name, pointer in self._pointers.items():
            prefix, own = _split(name, self._join_aux)
            if prefix:
                matched = self._matched.get(self._entry)
                if number != 0 or matched is None or matched == kInvalidNTupleIndex:
                    pointer._absent()
                    continue
                self._set(pointer, self._sources[1][1], own, matched)
            else:
                self._set(pointer, reader, own, local)

    def _set(self, pointer: RNTupleProcessorOptionalPtr, reader: RNTupleReader,
             name: str, entry: int) -> None:  # fmt: skip
        """One reader's value of one field, or that this reader has none of it."""
        if not _has(reader, name):
            pointer._absent()
            return
        from .fields import field_type as _type

        value = reader.column(name)[entry]
        kind = _type(reader._ntuple[name].cxx_type)
        pointer._set(value, kind)

    def _initialise(self) -> None:
        """The plan of entries, and the checks a join makes before the first entry is read."""
        if self._initialised:
            return
        self._initialised = True
        if self._join is None:
            self._plan = [
                (number, local, reader)
                for number, (_, reader, _) in enumerate(self._sources)
                for local in range(reader.GetNEntries())
            ]
            return
        self._check_join()
        main = self._sources[0][1]
        self._plan = [(0, local, main) for local in range(main.GetNEntries())]
        self._matched = _matches(self._sources[0][1], self._sources[1][1], self._join)

    def _check_join(self) -> None:
        """Refuse a join ROOT refuses: too many keys, a repeated key, or one the RNTuples
        this processor joins do not have."""
        assert self._join is not None
        for role, (_, reader, _) in zip(("primary", "auxiliary"), self._sources, strict=False):
            for field in self._join:
                if not _has(reader, field):
                    raise RException(
                        f'cannot create a join RNTupleProcessor: could not find join field '
                        f'"{field}" in {role} processor "{reader._ntuple.name}"'
                    )

    # -- printing ----------------------------------------------------------------------

    def PrintStructure(self, output: Any = None) -> None:
        """``PrintStructure([os])``: a box per RNTuple read - side by side for a join, one
        under another for a chain - with the RNTuple's name and where it is."""
        stream = cout if output is None else output
        boxes = [_box(spec.fNTupleName, _where(spec)) for _, _, spec in self._sources]
        lines = ([" ".join(each) for each in zip(*boxes, strict=False)] if self._join is not None
                 else [line for box in boxes for line in box])  # fmt: skip
        stream.write("".join(line + "\n" for line in lines))


def _check_join_fields(join: list[str]) -> None:
    """Refuse the joins ROOT refuses before reading anything: more keys than a join table
    keeps, or the same key named twice."""
    if len(join) > MAX_JOIN_FIELDS:
        raise RException(
            f"cannot create a join RNTupleProcessor: a maximum of {_spelled(MAX_JOIN_FIELDS)} "
            f"join fields is allowed, and {len(join)} were given"
        )
    if len(set(join)) != len(join):
        raise RException("cannot create a join RNTupleProcessor: the join fields must be unique")


def _spelled(number: int) -> str:
    """ROOT spells a small count in words in this refusal, so it is spelled here too."""
    return {1: "one", 2: "two", 3: "three", 4: "four"}.get(number, str(number))


def _split(name: str, prefix: str) -> tuple[str, str]:
    """A requested field's prefix - the auxiliary RNTuple a join names its fields by - and
    the field's own name."""
    if prefix and name.startswith(prefix + "."):
        return prefix, name[len(prefix) + 1:]
    return "", name


def _matches(primary: RNTupleReader, auxiliary: RNTupleReader, join: list[str]) -> dict[int, int]:
    """The auxiliary entry each primary entry is read with: the one whose join fields hold
    the same values, or - with no join fields - the entry of the same number."""
    if not join:
        paired = min(primary.GetNEntries(), auxiliary.GetNEntries())
        return {entry: entry for entry in range(paired)}
    mine = [primary.column(field) for field in join]
    theirs = [auxiliary.column(field) for field in join]
    found = {
        tuple(column[entry] for column in theirs): entry
        for entry in range(auxiliary.GetNEntries())
    }
    return {
        entry: found.get(tuple(column[entry] for column in mine), kInvalidNTupleIndex)
        for entry in range(primary.GetNEntries())
    }


def _where(spec: RNTupleOpenSpec) -> str:
    """Where an RNTuple is read from: its file's path, or the name of an open directory."""
    storage = spec.fStorage
    named = getattr(storage, "GetName", None)
    return str(storage) if named is None else str(named())


def _box(name: str, where: str) -> list[str]:
    """One RNTuple's box: its name over where it is, truncated as ROOT truncates them."""
    edge = "+" + "-" * (BOX_WIDTH - 2) + "+"
    return [edge, _row(name), _row(where), edge]


def _row(text: str) -> str:
    """One line of a box's text, cut to the room it has and padded to it."""
    cut = text if len(text) <= BOX_TEXT else text[: BOX_TEXT - 3] + "..."
    return "| " + cut.ljust(BOX_TEXT) + " |"


class _ProcessorIterator:
    """``RNTupleProcessor::RIterator``: an entry's number, loading each as it is stepped to."""

    def __init__(self, processor: RNTupleProcessor, entry: int) -> None:
        self._processor = processor
        self._at = (kInvalidNTupleIndex if entry == kInvalidNTupleIndex
                    else processor.LoadEntry(entry))  # fmt: skip

    def __deref__(self) -> int:
        """``*it``: the entry number the iterator is at."""
        return self._at

    @property
    def _position(self) -> int:
        """What tells the runtime's ``deref`` that this iterator is read through."""
        return self._at

    def __iadd__(self, step: Any) -> _ProcessorIterator:
        if self._at != kInvalidNTupleIndex:
            self._at = self._processor.LoadEntry(self._at + int(step))
        return self

    def __index__(self) -> int:
        return self._at

    __int__ = __index__

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _ProcessorIterator) and other._at == self._at

    def __ne__(self, other: object) -> bool:
        return not (isinstance(other, _ProcessorIterator) and other._at == self._at)

    __hash__ = None  # type: ignore[assignment]
